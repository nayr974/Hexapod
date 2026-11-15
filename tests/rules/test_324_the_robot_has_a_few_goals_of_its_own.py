"""TASK 324: the goals faculty, and the five readers that were waiting for it.

`personality.md` 6.1 and 3.8; the rules are `docs/rules/mind-faculties.md` s12.

**EVERY FIXTURE IS BUILT BY CALLING THE WRITER.** A goal row is `goals.mint`'s,
a stale goal is `goals.mint` called with a `now` fifteen days back, a digest is
`becoming.save_digest`'s, a mood row is `mood.tick`'s, a progress note is
`goals.apply_update`'s. No goal dict is written by hand anywhere in this file,
because a row shape invented here could pass a reader that the faculty's own
row would fail -- which is how `MoodInputs.drives` stayed empty for 39 days with
a passing suite.

**EVERY STAMP IS DERIVED FROM `BASE`, AND `BASE` IS READ FROM THE CLOCK.** The
staleness ladder is exactly the shape `make test-clock` exists to catch: a
literal `2026-10-30` fifteen days before a literal `now` would keep passing
while the arithmetic rotted, and a FUTURE literal stops measuring altogether
(131 B1.1). Noon is chosen so no fixture sits within twelve hours of a day
boundary.

EACH ARM NAMES THE MUTATION IT REDS ON, and each was seen to fail on the
pre-324 tree -- for the nine arms whose subject did not exist, by the absence of
`mind/goals.py` itself (`ModuleNotFoundError`), which is the strongest red there
is and the reason the two arms whose subject DID exist (`becoming`'s E1 offer,
and the mood baseline) name a mutation inside existing code instead.
"""

from __future__ import annotations

import datetime as _dt
import pathlib
from datetime import date as _date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.context import self_block
from brain.context.blocks import SELF_LINES
from brain.mind_loop.loop import MindConfig
from brain.store import Store
from mind.common import epoch, iso
from mind.digest import Digest as DigestPayload
from mind.nightly import Digest as Context

from mind import agenda, becoming, faculties, goals, mood, nightly

TZ = "America/Vancouver"
DAY = 86400.0


def _noon_today() -> float:
    """Local noon of today, read from the clock in this call.

    Not a literal: every interval below is `BASE - n * DAY`, so the fixture and
    the rule move together and the file cannot rot into a pass or a skip.
    """
    now = _dt.datetime.now(ZoneInfo(TZ))
    return now.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


BASE = _noon_today()
TARGET = _dt.datetime.fromtimestamp(BASE, ZoneInfo(TZ)).date()


#: **THE TREE UNDER TEST, DERIVED FROM THIS FILE AND NEVER SPELLED.**
#:
#: The two arms below assert that `brain.mind_loop.loop` resolved inside the
#: tree this file belongs to -- which is the right assertion and was added on
#: gx10-2's own advice: without it a source grep for a line of `loop.py` would
#: read the LIVE tree while the worktree's change sat unread (CLAUDE.md: "a bare
#: `make test` from a worktree without PYTHONPATH tests the live tree").
#:
#: It was written as a `startswith` on the literal worktree root 324 was built
#: in (`Repos/hexapod-324` on gx10-1), so **IT COULD ONLY EVER PASS IN THE TREE
#: THAT WROTE IT**: green on gx10-1's build worktree
#: and red on origin, on gx10-2, on the live tree and on every later worktree --
#: 2 failed / 31 passed as gx10-2 measured it, which blocked every push from that
#: box and the nightly receipt with it. The enforcement and the thing enforced
#: drifted apart with only one of them ever checked, which is this week's fault
#: family again and is what `check_live.py:25` cost before it.
#:
#: `tests/rules/<this file>` -> `parents[2]` is the repo root, so it resolves to
#: whichever worktree is running the suite and the claim travels.
#: `tests/test_push_gate.py:196`'s
#: `test_NO_BOX_PATH_IS_SPELLED_and_the_root_is_DERIVED` is the shape, and
#: `tests/test_no_worktree_root_is_spelled.py` is the CLASS arm that refuses the
#: next one anywhere under `tests/` or `tools/`.
ROOT = str(pathlib.Path(__file__).resolve().parents[2])


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


@pytest.fixture(autouse=True)
def _clean_registry():
    """The faculty registry is MODULE GLOBAL, so this file puts it back.

    `faculties.assemble()` fills `mind.nightly.FACULTIES` for the whole process,
    and `becoming.agenda_items` keys its offer on whether `goals` is in there.
    An arm here that assembled and walked away would change the answer for every
    later test in the session -- `tests/rules/test_mind_agenda.py` sorts after
    this file by name -- which is a test reaching into another test's premise.
    """
    before = list(nightly.FACULTIES)
    yield
    nightly.FACULTIES[:] = before


class Gateway:
    """The pool's gateway handle, stubbed. `mind/nightly.py`'s signature."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls.append({"messages": messages, "schema": schema, "consumer": consumer})
        if not self.replies:
            raise RuntimeError("no reply queued")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def ctx(gateway=None, *, day: _date = None, **digest) -> Context:
    return Context(target_date=day or TARGET, data=dict(digest), gateway=gateway)


def seed_interest(store, topic: str = "the window thread") -> str:
    """BRIEF 451: something a new goal may cite (an interest, `i1`). A goal is
    no longer minted from the robot's own intentions or events alone."""
    store.set("state", goals.INTERESTS_STATE, {"json": {goals.INTERESTS_MEMBER: [
        {"topic": topic, "charge": 0.5, "status": goals.INTERESTS_ACTIVE}]}},
        writer="test")
    return "i1"


def seed_digest(store, **fields) -> None:
    """Last night's digest, THROUGH `becoming.save_digest`."""
    becoming.save_digest(store, DigestPayload(date=TARGET.isoformat(), **fields))


def seed_mood(store, *, valence: float, at: float = BASE) -> dict[str, Any]:
    """A mood row through `mood.tick`, then `valence` forced to a chosen level.

    THE BASELINE IS THE TICK'S OWN. Only `valence` is moved, by a nudge through
    `mood.nudge`'s own clamp, so the pair the goals offer compares is the pair
    one tick derived -- which is the whole reason task 324 put the baseline on
    the row.
    """
    row = mood.tick(store, at, inputs=mood.MoodInputs(present=()))
    baseline = float(row["valence_baseline"])
    row["valence"] = valence
    store.set("state", "mind.mood", {"json": row}, writer="test")
    return {"valence": valence, "baseline": baseline}


# ------------------------------------------------- 1. registration and the knob


def test_the_faculty_is_REGISTERED_at_ORDER_46_with_deps_becoming():
    """s4.4's reserved slot, filled. ORDER 46, between `interests` and `curiosity`.

    MUTATION IT REDS ON: drop `"goals"` from `faculties.ENGINE_MODULES`, or
    drop the `register(...)` call from `goals.register_faculties`. Either leaves
    the slot reserved and empty, which is the pre-324 state.
    """
    registry = {f.name: f for f in faculties.assemble()}
    assert "goals" not in faculties.skipped(), faculties.skipped()
    faculty = registry.get("goals")
    assert faculty is not None, sorted(registry)
    assert faculty.order == faculties.ORDER["goals"] == 46
    #: BRIEF 471 (3): still after `becoming`, and now after the curate steps too.
    assert faculty.deps == goals.AFTER and faculty.deps[0] == "becoming"
    assert faculty.run is goals.nightly


def test_the_knob_is_an_ALLOWLIST_default_ON_and_reaches_health_mind():
    """`BRAIN_MIND_GOALS`, default ON, published on `/health.mind`.

    THE NAME HAS ONE OWNER: `MindConfig` reads `goals.ENABLED_ENV`, so the two
    readers of the knob cannot disagree about which env line the operator set.
    ALLOWLIST and not denylist: a typo (`BRAIN_MIND_GOALS=yess`) leaves it OFF
    once it has been set at all, and never turns it on.

    MUTATION IT REDS ON: default `goals: bool = False` in `MindConfig`; or read
    the knob with `app._flag` (a denylist, where `"yess"` reads as on); or drop
    the `"goals"` block from `/health.mind`.
    """
    assert goals.ENABLED_ENV == "BRAIN_MIND_GOALS"
    assert goals.ENABLED_DEFAULT is True
    assert goals.enabled({}) is True
    assert goals.enabled({"BRAIN_MIND_GOALS": "1"}) is True
    assert goals.enabled({"BRAIN_MIND_GOALS": "0"}) is False
    #: The allowlist, stated as a property and not as a list: anything that is
    #: not one of the four true words is OFF.
    assert goals.enabled({"BRAIN_MIND_GOALS": "yess"}) is False
    assert goals.enabled({"BRAIN_MIND_GOALS": "ON"}) is True

    assert MindConfig.from_env({}).goals is True
    assert MindConfig.from_env({"BRAIN_MIND_GOALS": "0"}).goals is False
    assert MindConfig.from_env({"BRAIN_MIND_GOALS": "yess"}).goals is False

    #: THE SURFACE, by name. `/health.mind` is where a knob's live value is read
    #: from the running child, so the key has to be there for the restart's step
    #: line to be able to quote it.
    from brain.mind_loop import loop as loop_mod

    source = (loop_mod.__file__ or "")
    assert source.startswith(ROOT), (source, ROOT)
    assert '"goals": {"enabled": self.config.goals,' in \
        open(source, encoding="utf-8").read()


def test_the_knob_OFF_registers_nothing_and_that_is_the_whole_way_back(monkeypatch):
    """Off, the slot is empty again -- which is what makes E1's offer resume.

    **THE REGISTRY IS CLEARED FIRST, AND THAT IS NOT A CONVENIENCE.**
    `nightly.register` is idempotent BY NAME and `assemble` does not unregister
    anything -- so an earlier `assemble()` in this session (five other test
    files call one, and `-p randomly` decides which runs first) leaves a
    `goals` faculty in `FACULTIES` that this call cannot remove. Without the
    unregister the arm passed alone and failed in the suite, which is the
    order-dependence this file's own autouse fixture exists for, caught in the
    span's run rather than by reading.

    MUTATION IT REDS ON: read the knob anywhere but `register_faculties` (e.g.
    only in `MindConfig`), so the faculty registers and writes
    `state.mind.goals` with the knob off.
    """
    monkeypatch.setenv("BRAIN_MIND_GOALS", "0")
    nightly.unregister("goals")
    registry = {f.name: f for f in faculties.assemble()}
    assert "goals" not in registry
    assert goals.registered() is False


# ----------------------------------------------------- 2. the nightly model call


def test_a_seeded_digest_with_ONE_INTENTION_and_NO_GOALS_mints_EXACTLY_ONE(store):
    """Clause 1 and the brief's first named arm.

    One intention in last night's digest, an empty goal list, and the pass mints
    exactly ONE goal carrying an ACTIVE next step -- active in
    `_activate_next_step`'s sense, which is the only sense the rule has.

    MUTATION IT REDS ON: raise `goals.NEW_MAX` above 1 (two `new` rows land and
    the count is 2); or skip `_activate_next_step` on the mint path (the step
    arrives as the model's inert phrase instead of the fallback).
    """
    seed_digest(store, intentions=["get better at noticing when he is tired"],
                day_summary="a quiet day at the desk")
    cite = seed_interest(store, "how Ryan is at the end of the day")
    gateway = Gateway({
        "update": [],
        #: TWO offered, one allowed: the cap is this faculty's and not the
        #: model's good behaviour.
        "new": [
            {"title": "Notice when Ryan is tired", "kind": "relational",
             "horizon": "ongoing", "motivation": "I want to be easier to be around",
             "next_step": "check his voice at the end of the day", "cites": [cite]},
            {"title": "A second thing", "next_step": "ask him about it tomorrow",
             "cites": [cite]},
        ],
        "focus": "",
    })
    out = goals.nightly(store, ctx(gateway, intentions=["get better at noticing"],
                                   day_summary="a quiet day"), TARGET)

    assert out["minted"] == 1, out
    assert "skipped" not in out, out
    assert len(gateway.calls) == 1 and gateway.calls[0]["consumer"] == "goals.nightly"

    state = goals.load(store)
    assert len(state["goals"]) == 1
    goal = state["goals"][0]
    assert goal["title"] == "Notice when Ryan is tired"
    assert goal["status"] == "active"
    assert goal["kind"] == "relational"
    assert goal["next_step"] == "check his voice at the end of the day"
    assert goal["next_step"] != goals.ACTIVE_FALLBACK
    #: The id is a slug, which is what lets `perform` look it up again off the
    #: agenda row's `slug(subject)`.
    assert goal["id"] == "notice when ryan is tired"


def test_the_call_is_SKIPPED_AND_STAMPED_with_no_goals_and_nothing_to_mint_from(store):
    """Clause 1: "SKIPPED AND STAMPED when there are no goals and nothing to
    mint from".

    STAMPED IN TWO PLACES, because they have two readers: the outcome dict
    reaches the `jobs` row and `/health.nightly`, and `last_pass` on the state
    row is all a reader of `state.mind.goals` has. A skipped night and a night
    that never ran are different facts.

    MUTATION IT REDS ON: call the model unconditionally (the gateway raises
    "no reply queued" and the outcome carries a gap instead of a skip); or
    return the skip without writing `last_pass` (the row cannot say so).
    """
    gateway = Gateway()  # any call at all raises
    out = goals.nightly(store, ctx(gateway), TARGET)
    assert "no goals and nothing to mint from" in out["skipped"]
    assert gateway.calls == []
    assert goals.load(store)["last_pass"]["skipped"] == out["skipped"]

    #: AND IT IS NOT SKIPPED with something citable (BRIEF 451: his turns,
    #: an interest, a worked topic or a resolved curiosity; the digest's own
    #: events and intentions are context and no longer a source).
    cite = seed_interest(store, "his kettle")
    out2 = goals.nightly(store, ctx(Gateway({"new": [{"title": "Learn his kettle",
                                                      "cites": [cite]}]}),
                                    events=["the kettle boiled over"]), TARGET)
    assert "skipped" not in out2, out2
    assert out2["minted"] == 1


def test_an_UNKNOWN_ID_is_DROPPED_AND_COUNTED(store):
    """Clause 1: "unknown ids DROPPED AND COUNTED".

    A PREFIX IS NEVER MATCHED. s12's own `find` resolved a prefix when
    unambiguous; a near-miss of that kind is a hallucination and turning it
    into an edit of a real goal is the opposite of counting it. BRIEF 479 (3)
    changed one thing: the nightly pass's `resolve` folds case, spaces,
    underscores and hyphens and tries the titles, so the title spelled with
    capitals now updates its goal (11-13's `audit_internal_...` drop); `find`
    itself stays exact.

    MUTATION IT REDS ON: fall back to a prefix match in `goals.resolve` or any
    loosening of `goals.find` (the asserts on `find` below).
    """
    goals.save(store, {**goals.empty_state()}, now=BASE)
    state = goals.load(store)
    goals.mint(state, title="Notice when Ryan is tired", now=BASE,
               next_step="check his voice tomorrow")
    goals.save(store, state, now=BASE)

    gateway = Gateway({"update": [
        {"id": "notice when", "progress_delta": 0.2},            # a prefix
        {"id": "Notice when Ryan is tired", "progress_delta": 0.2},  # the title
        {"id": "notice when ryan is tired", "progress_delta": 0.1},  # the real id
    ], "new": [], "focus": "nope"})
    out = goals.nightly(store, ctx(gateway, events=["something"]), TARGET)
    assert out["updated"] == 2
    #: One unknown update id (the prefix) and one unknown `focus`.
    assert out["dropped_ids"] == 2, out
    assert goals.load(store)["goals"][0]["progress"] == pytest.approx(0.3)

    #: **THE RESOLVER ITSELF, DIRECTLY.** The count above is produced by TWO
    #: guards -- the `known` set taken before anything is applied, and `find`'s
    #: exactness -- so loosening either one alone leaves the count right and
    #: the arm green. The two assertions below are about `find` and nothing
    #: else, which is the only way a mutation to it can be seen.
    row = goals.load(store)
    assert goals.find(row, "notice when ryan is tired") is not None
    assert goals.find(row, "notice when") is None, "a prefix resolved to a real goal"
    assert goals.find(row, "Notice when Ryan is tired") is None
    assert goals.find(row, "") is None


# ------------------------------------------- 3. the deterministic rules, first


def test_untouched_15_THEN_46_DAYS_is_paused_then_abandoned_by_DECAY_ALONE(store):
    """Clause 2 and the brief's named arm: "paused and abandoned BY `decay`
    ALONE WITH NO MODEL CALL".

    NO MODEL CALL IS THE HALF THAT MATTERS, and it is asserted by handing in a
    gateway that RAISES on any call rather than by counting zero: a gateway that
    answers nothing and a gateway that is never asked look identical from a
    count of applied updates.

    BOTH DAYS COME FROM ONE MINT, moved forward -- the goal is minted at
    `BASE - 15*DAY` and `BASE - 46*DAY`, so the stamp under test is the one the
    writer wrote.

    MUTATION IT REDS ON: move `decay_goals` after the model call (the ladder
    still runs, but a night whose call failed leaves it unapplied, and the
    second leg of this arm -- which never reaches the call at all -- never runs
    it); or test `>=` where the rule says `>` (14 days exactly would pause).
    """
    state = goals.empty_state()
    goals.mint(state, title="Finish the window thread", now=BASE - 15 * DAY,
               next_step="read the thread again on Friday")
    goals.save(store, state, now=BASE - 15 * DAY)

    out = goals.nightly(store, ctx(Gateway(), day=TARGET), TARGET)
    assert out["decay"]["paused"] == 1, out
    assert goals.load(store)["goals"][0]["status"] == "paused"

    #: FOURTEEN DAYS EXACTLY DOES NOT PAUSE -- the rule is ">14 d", and the
    #: boundary is where an off-by-one lives.
    fresh = goals.empty_state()
    goals.mint(fresh, title="Still fine", now=BASE - 14 * DAY,
               next_step="check it on Monday")
    assert goals.decay_goals(fresh, BASE) == {"paused": 0, "abandoned": 0, "over_cap": 0}

    old = goals.empty_state()
    goals.mint(old, title="Finish the window thread", now=BASE - 46 * DAY,
               next_step="read the thread again on Friday")
    goals.save(store, old, now=BASE - 46 * DAY)
    out2 = goals.nightly(store, ctx(Gateway(), day=TARGET), TARGET)
    assert out2["decay"]["abandoned"] == 1, out2
    after = goals.load(store)
    assert after["goals"] == []
    assert [g["status"] for g in after["archived"]] == ["abandoned"]
    #: THE SKIP IS WHY NO CALL WAS MADE on the second leg, and it is still a
    #: skip even though the ladder did work: the ladder is not something to
    #: mint from.
    assert "skipped" in out2


def test_an_ONGOING_horizon_TRIPLES_both_rungs(store):
    """s12: "`ongoing` horizon multiplies both by 3", and the brief repeats it.

    MUTATION IT REDS ON: drop `_mult` (a 40-day ongoing goal pauses); or apply
    the multiplier to the pause rung only (a 140-day one survives abandonment).
    """
    state = goals.empty_state()
    goals.mint(state, title="Get better at listening", horizon="ongoing",
               now=BASE - 40 * DAY, next_step="notice one thing tomorrow")
    assert goals.decay_goals(state, BASE)["paused"] == 0
    assert state["goals"][0]["status"] == "active"

    state2 = goals.empty_state()
    goals.mint(state2, title="Get better at listening", horizon="ongoing",
               now=BASE - 44 * DAY, next_step="notice one thing tomorrow")
    assert goals.decay_goals(state2, BASE)["paused"] == 1

    state3 = goals.empty_state()
    goals.mint(state3, title="Get better at listening", horizon="ongoing",
               now=BASE - 140 * DAY, next_step="notice one thing tomorrow")
    assert goals.decay_goals(state3, BASE)["abandoned"] == 1


def test_a_SIXTH_active_goal_PAUSES_THE_STALEST(store):
    """Clause 2 and the brief's named arm: "five active, the stalest paused
    beyond".

    THE STALEST IS THE ONE PAUSED, which is why each goal is minted at its own
    `now`: a cap that paused the newest, or the first in list order, would pass
    a test that only counted five.

    THE LADDER IS THE ONE ENFORCER, for every route into the list -- which is
    why `mint` does not cap and `nightly` caps the MODEL's `new` rows only
    (s12's own division: `op_set` applies no cap, `apply_model` does). A sixth
    active goal also arrives when a paused goal is worked on again, and a cap
    applied only at the door would never see that.

    MUTATION IT REDS ON: sort the overflow by `last_progressed` ASCENDING and
    take `[:overflow]` (the freshest goal is paused); or run the cap before the
    staleness ladder (a goal about to be abandoned spends the slot); or move the
    cap back into `mint` (the sixth goal never exists and `over_cap` is 0 --
    which is how this arm first passed for the wrong reason).
    """
    state = goals.empty_state()
    for n in range(6):
        #: Goal 0 is the stalest at 6 days, goal 5 the freshest at 1 day -- all
        #: inside the 14-day pause rung, so the CAP is the only rule that can
        #: fire here and the arm cannot pass for the ladder's reason.
        goals.mint(state, title=f"Goal number {n}", now=BASE - (6 - n) * DAY,
                   next_step="check it tomorrow")
    counts = goals.decay_goals(state, BASE)
    assert counts == {"paused": 0, "abandoned": 0, "over_cap": 1}, counts
    by_id = {g["id"]: g for g in state["goals"]}
    assert by_id["goal number 0"]["status"] == "paused"
    assert sum(1 for g in state["goals"] if g["status"] == "active") == goals.ACTIVE_CAP == 5
    assert all(by_id[f"goal number {n}"]["status"] == "active" for n in range(1, 6))

    #: AND THE MODEL PATH'S SIXTH COMPETES (BRIEF 486; was refused on the
    #: count): the night's cited newcomer is stronger than the stalest active
    #: goal, which is paused with `displaced_by`, and the active set stays five.
    assert len([g for g in state["goals"] if g["status"] == "active"]) == 5
    goals.save(store, state, now=BASE)
    cite = seed_interest(store)
    out = goals.nightly(store, ctx(Gateway({"new": [{"title": "A seventh thing",
                                                     "next_step": "check it tomorrow",
                                                     "cites": [cite]}]}),
                                   events=["something happened"]), TARGET)
    assert out["minted"] == 1 and out["new_over_cap"] == 0 and out["displaced"] == 1, out
    after = goals.load(store)
    assert goals.find(after, "a seventh thing")["status"] == "active"
    #: the stalest active one (goal 1, 5 days) was the one displaced; these
    #: fixture goals cite nothing, so 471's rule then retires them to the archive
    gone = [g for g in [*after["goals"], *after["archived"]]
            if g.get(goals.DISPLACED_BY_FIELD)]
    assert [g["id"] for g in gone] == ["goal number 1"], gone
    assert gone[0][goals.DISPLACED_BY_FIELD]["title"] == "A seventh thing"


def test_a_PLUS_0_5_delta_lands_as_PLUS_0_3_and_a_NEGATIVE_one_leaves_last_progressed(store):
    """Clause 2 and the brief's named arm, both halves in one place.

    s12, Progress: "delta clamped +-0.3 in the model path; only a positive delta
    refreshes `last_progressed`". The second half is a staleness rule wearing a
    progress rule's clothes: a goal the model keeps marking DOWN is a goal
    nobody is working on, and refreshing its stamp would keep it off the ladder
    for ever.

    MUTATION IT REDS ON: clamp the PROGRESS to +-0.3 instead of the DELTA
    (0.5 arrives whole against 0..1 headroom); or refresh `last_progressed` on
    every delta rather than on a positive one.
    """
    state = goals.empty_state()
    goal = goals.mint(state, title="Finish the window thread", now=BASE - 5 * DAY,
                      next_step="read it again on Friday")
    minted_at = goal["last_progressed"]

    applied = goals.apply_update(state, goal, {"progress_delta": 0.5}, now=BASE)
    assert applied["delta"] == pytest.approx(goals.DELTA_CLAMP) == pytest.approx(0.3)
    assert goal["progress"] == pytest.approx(0.3)
    assert goal["last_progressed"] == iso(BASE)

    #: A NEGATIVE DELTA MOVES THE PROGRESS AND NOT THE CLOCK.
    goal["last_progressed"] = minted_at
    applied = goals.apply_update(state, goal, {"progress_delta": -0.9}, now=BASE)
    assert applied["delta"] == pytest.approx(-0.3)
    assert goal["progress"] == pytest.approx(0.0)
    assert goal["last_progressed"] == minted_at, "a negative delta refreshed the stamp"


# ------------------------------------------------------- 4. the artefact rule


def test_a_PROJECT_marked_done_whose_note_NAMES_NOTHING_STAYS_ACTIVE(store):
    """Clause 2, 6.1's "prose cannot complete a project", and the brief's arm.

    AND THE NOTE IS KEPT. "a note without one KEEPS THE GOAL ACTIVE with the
    note kept" -- the robot's account of what it did is worth keeping even when
    it finished nothing, so the note lands on the row BEFORE the status is read
    and the refusal does not take it back with it.

    ONLY A PROJECT is held to the rule: a practice leaves no artefact by
    definition, and holding one to it would mean a practice goal that can never
    close.

    MUTATION IT REDS ON: read the status before the note (a `done` is judged
    against yesterday's note); or apply the rule to every kind (the practice leg
    below stays active); or drop the kind test entirely (the project closes on
    prose).
    """
    state = goals.empty_state()
    project = goals.mint(state, title="Write a playlist note", kind="project",
                         now=BASE - DAY, next_step="draft it tomorrow")
    out = goals.apply_update(state, project, {
        "status": "done",
        "progress_note": "I made real progress on it and it feels close now",
    }, now=BASE)
    assert out["artefact_refused"] is True
    assert project["status"] == "active"
    assert project["progress_note"] == \
        "I made real progress on it and it feels close now"
    assert project["log"][-1]["note"] == project["progress_note"]

    #: THE SAME GOAL, THE SAME `done`, A NOTE THAT NAMES THE RESIDUE.
    out = goals.apply_update(state, project, {
        "status": "done",
        "progress_note": "wrote memory/playlist_sunday_morning.md and played it for him",
    }, now=BASE)
    assert out["artefact_refused"] is False
    assert project["status"] == "done" and project["progress"] == 1.0

    #: A PRACTICE closes on its own say-so.
    practice = goals.mint(state, title="Listen more carefully", kind="practice",
                          now=BASE - DAY, next_step="notice one thing tomorrow")
    out = goals.apply_update(state, practice, {
        "status": "done", "progress_note": "it has become ordinary now",
    }, now=BASE)
    assert out["artefact_refused"] is False
    assert practice["status"] == "done"


@pytest.mark.parametrize("note,names", [
    ("wrote memory/playlist_sunday_morning.md", True),
    ("resolved curiosity:kettle-clicks-twice", True),
    ("added a row to the ledger for it", True),
    ("told him the whole plan over dinner", True),
    ("finished a draft of the note", True),
    ("I made real progress", False),
    ("made a real effort this week", False),
    ("kept at it, it is coming along", False),
    ("it feels much closer than it did", False),
    ("", False),
])
def test_what_COUNTS_as_naming_an_artefact(note, names):
    """The three admissible forms -- a file, a row, a thing said or made.

    THE STRIP RUNS FIRST and can only make this test STRICTER: "made progress"
    and "made a real effort" lose their object before the probe, so a paraphrase
    the strip does not know costs a close and never grants one -- the safe
    direction for a rule whose whole point is that prose cannot finish a
    project. `_activate_next_step` strips inert idioms the same way and for the
    same reason.

    MUTATION IT REDS ON: drop `_ABSTRACT_OBJECT_RE`'s strip (the two "progress"
    notes close a project); or drop the determiner test and accept a bare verb
    ("kept at it" has no verb in the list, but "made" alone would then pass).
    """
    assert goals.names_artefact(note) is names, note


# ------------------------------------------------- 5. the inverted step rule


def test_an_INERT_next_step_is_REPLACED_and_one_with_a_verb_is_KEPT(store):
    """Clause 3 and the brief's arm. s12's INVERTED rule, Ryan's call 2026-06-17.

    THE RULE IS AN ALLOWLIST OF ACTION AND CUE SHAPES, not a blocklist of
    holding postures: "a blocklist leaks on every paraphrase, so we INVERT".
    So the arm checks both directions -- a kept step and a replaced one -- and
    the replaced one is replaced by the ONE fixed sentence, because a rotating
    phrasing would make "did the backstop fire" unanswerable from the row.

    MUTATION IT REDS ON: return the text unchanged when neither pattern matches
    (the holding postures survive); or stop stripping `_INERT_IDIOM_RE` before
    the probe ("play it by ear" contains `play`, an action verb, and would be
    kept).
    """
    assert goals._activate_next_step("check his voice at the end of the day") == \
        "check his voice at the end of the day"
    assert goals._activate_next_step("ask him about it tomorrow") == \
        "ask him about it tomorrow"
    #: A CUE WITH NO VERB IS STILL ACTIVE -- the rule is action OR cue.
    assert goals._activate_next_step("when he next mentions the hall light") == \
        "when he next mentions the hall light"

    #: BRIEF 480 (2): an inert step is NO step, never the placeholder.
    for inert in ("let it rest", "play it by ear", "same posture", "wait and see",
                  "let it arrive on its own", "", "   ", goals.ACTIVE_FALLBACK):
        assert goals._activate_next_step(inert) == "", inert

    #: AND IT RUNS ON EVERY WRITE, which is the claim that matters: the model's
    #: own inert phrase never reaches the row.
    state = goals.empty_state()
    goal = goals.mint(state, title="A thing", now=BASE, next_step="let it rest")
    assert goal["next_step"] == ""
    out = goals.apply_update(state, goal, {"next_step": "let it sit for a while"}, now=BASE)
    assert out["step_replaced"] is True
    assert goal["next_step"] == ""
    out = goals.apply_update(state, goal, {"next_step": "draft it on Friday"}, now=BASE)
    assert out["step_replaced"] is False
    assert goal["next_step"] == "draft it on Friday"


# ----------------------------------------------- 6. the focus goal's two readers


def test_the_SELF_BLOCKS_LINE_11_carries_the_focus_title(store):
    """Clause 4, and §6 line 11's first writer since task 77 Part B removed it.

    THE LINE IS COMPOSED FROM THE ROW THE FACULTY WROTE, read through the block's
    own `compose` with `mind.goals` in the read set -- both halves, because
    `SELF_LINES` is the read set and a renderer with no entry there would never
    be handed its row.

    MUTATION IT REDS ON: drop `("mind.goals", ...)` from `blocks.SELF_LINES`
    (the row is never fetched and the line is absent on the live path); or drop
    the `LineSpec` from `self_block.LINES`; or render the line in `self_block`
    from `goals[]` instead of reading `goal_line` (two spellings of s12's Focus
    rule, which is the fault the precomputed line avoids).
    """
    state = goals.empty_state()
    goals.mint(state, title="Finish the window thread", now=BASE - 3 * DAY,
               next_step="read it again on Friday")
    goals.mint(state, title="Learn his kettle", now=BASE - DAY,
               next_step="listen for the second click tonight")
    goals.save(store, state, now=BASE)

    row = goals.load(store)
    #: THE FOCUS IS THE MOST RECENTLY PROGRESSED ACTIVE GOAL (s12's Focus rule),
    #: so it is the kettle and not the first in list order.
    assert row["focus_id"] == "learn his kettle"
    assert row["goal_line"] == \
        "Working toward: Learn his kettle (next: listen for the second click tonight)"

    assert "mind.goals" in dict(SELF_LINES)
    lines = self_block.compose({"mind.goals": row}, now=BASE, tz=TZ)
    assert row["goal_line"] in lines
    #: §6's SUFFIX stays off: since 454 it renders only under `reach_out.hint`'s
    #: five conditions, and this read set carries no room, mood or budget row.
    assert "a good moment to share" not in " ".join(lines)
    #: AND LINE 11 SITS WHERE §6 PUTS IT -- the order is a priority order and
    #: `_cap_lines` drops from the end.
    names = [spec.name for spec in self_block.LINES]
    assert names.index("concept") < names.index("goal") < names.index("intent")


def test_focus_goal_REACHES_mood_appraise_and_43_FIRES(store):
    """Clause 4: "`focus_goal` reaches `mood`, so appraisals 43 and 44 fire for
    the first time".

    `MoodInputs.focus_goal` was a declared field whose constructor never filled
    it, so rules 43 (`focused`, "deep in <title>") and 44 (`confused`, "stuck
    on <title>") have never once fired. This drives BOTH: the producer
    (`read_inputs` fills the field) and the consumer (a real `mood.tick` raises
    the episode), because a producer with a passing test and no firing consumer
    is exactly how `drives` stayed empty for 39 days.

    MUTATION IT REDS ON: remove `focus_goal=_focus_goal(store)` from
    `read_inputs`' `MoodInputs(...)` call -- the field takes its `None` default
    again and both episodes vanish; or hand `last_progressed` through as the ISO
    string instead of epoch seconds (the days-since arithmetic in 43/44 reads a
    string).
    """
    state = goals.empty_state()
    #: FRESH: progressed inside `GOAL_FRESH_DAYS` (2.0).
    goals.mint(state, title="Learn his kettle", now=BASE - 0.5 * DAY,
               next_step="listen for the second click tonight")
    goals.save(store, state, now=BASE)

    inputs = mood.read_inputs(store, BASE)
    assert inputs.focus_goal is not None, "focus_goal still has no producer"
    assert inputs.focus_goal.title == "Learn his kettle"
    assert inputs.focus_goal.last_progressed == pytest.approx(BASE - 0.5 * DAY, abs=1.0)

    #: 43 NEEDS SOMEBODY HERE ("someone here and the goal is fresh"), so the
    #: room is seeded through the row perception writes.
    store.set("state", "room_now", {"json": {
        "ts": iso(BASE), "camera_ok": True, "people": 1, "unknowns": 0,
        "names": ["ryan"]}}, writer="test")
    row = mood.tick(store, BASE)
    episodes = row.get("episodes") or {}
    assert "focused" in episodes, episodes
    assert episodes["focused"]["source"] == "appraise:goal"
    assert "Learn his kettle" in episodes["focused"]["nuance"]

    #: 44, THE OTHER SIDE: stalled past `GOAL_STALL_DAYS` (4.0), and NOT gated
    #: on presence.
    stale = goals.empty_state()
    goals.mint(stale, title="Finish the window thread", now=BASE - 6 * DAY,
               next_step="read it again on Friday")
    goals.save(store, stale, now=BASE)
    store.set("state", "room_now", {"json": {
        "ts": iso(BASE), "camera_ok": True, "people": 0, "unknowns": 0,
        "names": []}}, writer="test")
    store.set("state", "mind.mood", {"json": {}}, writer="test")
    row = mood.tick(store, BASE + 900.0)
    episodes = row.get("episodes") or {}
    assert "confused" in episodes, episodes
    assert episodes["confused"]["source"] == "appraise:goalstall"
    assert "Finish the window thread" in episodes["confused"]["nuance"]


def test_mood_tick_writes_the_BASELINE_beside_the_VALENCE(store):
    """TASK 324's one edit inside `mood`: `valence_baseline` on the row.

    "Is the mood above its baseline" -- 6.1's bright mood, the gate on the
    agenda offer -- could not be answered by a reader of `state.mind.mood` at
    all: the valence was there and the baseline was derived and dropped. The
    pair is written in the statement block that derived it, which is 212's rule
    for `circadian_mult`: the pair on one row is ONE reading.

    MUTATION IT REDS ON: drop the `state["valence_baseline"] = round(vb, 4)`
    line -- `goals.agenda_items` then fails closed on every row and the offer
    can never appear, which is a silence rather than a failure.
    """
    row = mood.tick(store, BASE, inputs=mood.MoodInputs(present=()))
    assert isinstance(row.get("valence_baseline"), float)
    stored = store.get("state", "mind.mood")["json"]
    assert stored["valence_baseline"] == row["valence_baseline"]

    #: **A MOVING CONTROL, NOT A SECOND SPELLING OF RULE 9.** Re-deriving
    #: `valence_baseline(...)` here would be the very duplication the field
    #: exists to avoid -- and it would read a different `alone` and `weather`
    #: than the tick did, so it could agree by luck. Instead: move ONE declared
    #: term (rules 21-22's offset, through `mood.apply_rebalance`, the writer)
    #: and assert the published baseline moves by exactly that much.
    before = row["valence_baseline"]
    moved = dict(stored)
    mood.apply_rebalance(moved, 0.1, "a steadier week", BASE)
    store.set("state", "mind.mood", {"json": moved}, writer="test")
    again = mood.tick(store, BASE + 1.0, inputs=mood.MoodInputs(present=()))
    assert again["valence_baseline"] == pytest.approx(before + 0.1, abs=1e-3)


# ------------------------------------------------------------ 7. the agenda


def test_the_offer_appears_ABOVE_baseline_and_NOT_BELOW(store):
    """Clause 5: origin `goal` at 6.0, offered only on a bright mood.

    FAIL CLOSED ON AN ABSENT BASELINE, which is `mind-inner-voice.md` s6's own
    rule for the reach-out gate ("fail CLOSED on a missing/corrupt budget
    (anti-nag)"): a row written before 324 carries no baseline, and a robot that
    raised goals because a field was absent would be the worse failure.

    MUTATION IT REDS ON: drop the `_bright` test (the offer appears below
    baseline too); or treat a missing `valence_baseline` as 0.0 (the absent-row
    leg offers an item on a row that cannot say whether the mood is bright).
    """
    state = goals.empty_state()
    goals.mint(state, title="Learn his kettle", now=BASE - DAY,
               next_step="listen for the second click tonight")
    goals.save(store, state, now=BASE)

    #: NO MOOD ROW AT ALL: nothing offered.
    assert goals.agenda_items(store, now=BASE) == []

    #: **A PRE-324 ROW: A VALENCE AND NO BASELINE.** This is the leg the fail-
    #: closed rule is actually about, and it is a different store state from
    #: "no row" -- a reader that treated the missing field as 0.0 would offer
    #: an item on a row that cannot say whether the mood is bright, while the
    #: no-row leg above would still pass. Built by ticking and then removing
    #: the one field, so everything else on the row is the tick's.
    pre324 = dict(mood.tick(store, BASE, inputs=mood.MoodInputs(present=())))
    pre324["valence"] = 0.9
    pre324.pop("valence_baseline")
    store.set("state", "mind.mood", {"json": pre324}, writer="test")
    assert goals.agenda_items(store, now=BASE) == [], \
        "an absent baseline was read as a number"

    levels = seed_mood(store, valence=0.0)
    assert levels["valence"] < levels["baseline"]
    assert goals.agenda_items(store, now=BASE) == []

    levels = seed_mood(store, valence=levels["baseline"] + 0.2)
    items = goals.agenda_items(store, now=BASE)
    assert len(items) == 1, items
    one = items[0]
    assert one.origin == goals.ORIGIN == "goal"
    assert one.value == agenda.VALUE_BY_ORIGIN["goal"] == 6.0
    #: EQUAL TO `becoming`'S BY DECLARATION, which is the brief's own word.
    assert agenda.VALUE_BY_ORIGIN["goal"] == agenda.VALUE_BY_ORIGIN["becoming"]
    assert one.best_moment == agenda.MOMENT_ATTENTIVE
    assert one.shelf == agenda.SHELF_LIFE_S["goal"]
    #: The subject is the ID, which survives `as_row`'s own `slug(subject)` --
    #: the one property `perform` needs to look the goal up again.
    assert one.subject == "learn his kettle"
    assert one.as_row(now=BASE)["subject"] == "learn his kettle"
    #: THE ID IS THE SLUGGED TITLE, and that is the bargain `intentions`
    #: already strikes (`intention_id` is `slug(do)[:48]`): the subject has to
    #: be resolvable back to the row, and decision 107 withdrew the reading
    #: under which the robot's own words were a thing to keep off a row. What
    #: does NOT travel is the goal's `next_step`, `motivation` and progress
    #: note -- the sentences that say what it is DOING about it.
    row = one.as_row(now=BASE)
    assert "second click" not in str(row)

    #: THE ORIGIN IS DECLARED IN BOTH TABLES. An origin absent from `ORIGINS` is
    #: an UNDECLARED origin taking `DEFAULT_VALUE` by fallback, which is task
    #: 213 step 2b's whole finding.
    assert "goal" in agenda.ORIGINS


def test_the_last_raise_is_PRESSURE_and_raising_is_not_progress(store):
    """Clause 5: "not raised within 3 days (`last_proactive_at`) -- raising is
    TIMING, not progress". BRIEF 484 (1): the 3 days are now the gate's
    `goal_raised` pressure, not a refusal here (`test_484_*`).

    AND THE STAMP HAS A WRITER. `goals.raised` is it, and
    `brain/social/perform.py` calls it on the raise that actually spoke -- a
    field with no writer could never close this window, which is the fossil
    family this repo keeps finding.

    MUTATION IT REDS ON: stop stamping `last_proactive_at` in `goals.raised`
    (the raise would leave no pressure); or refresh
    `last_progressed` in `goals.raised` (raising would count as progress and
    keep a never-worked goal off the staleness ladder for ever).
    """
    state = goals.empty_state()
    goals.mint(state, title="Learn his kettle", now=BASE - DAY,
               next_step="listen for the second click tonight")
    goals.save(store, state, now=BASE)
    levels = seed_mood(store, valence=0.9)
    assert levels["valence"] > levels["baseline"]
    assert len(goals.agenda_items(store, now=BASE)) == 1

    before = goals.load(store)["goals"][0]
    assert goals.raised(store, "learn his kettle", now=BASE) is not None
    after = goals.load(store)
    assert epoch(after["last_proactive_at"]) == pytest.approx(BASE, abs=1.0)
    #: TIMING, NOT PROGRESS: neither the stamp the ladder reads nor the number.
    assert after["goals"][0]["last_progressed"] == before["last_progressed"]
    assert after["goals"][0]["progress"] == before["progress"]

    #: BRIEF 484 (1): no 3-day refusal; the raise is the gate's pressure.
    assert len(goals.agenda_items(store, now=BASE)) == 1
    assert goals.raised_pressure(after, now=BASE) == pytest.approx(goals.RAISED_W)
    assert goals.raised_pressure(after, now=BASE + DAY) < goals.RAISED_W

    #: A RAISE AGAINST AN ID NO GOAL ANSWERS RETURNS None rather than stamping
    #: the window, so `perform` can log the miss instead of closing a window
    #: nothing opened.
    assert goals.raised(store, "no such goal", now=BASE) is None


def test_the_SEVENTH_agenda_writer_is_wired_and_its_knob_SUBTRACTS():
    """The writer reaches `agenda.collect`, and the knob takes it out again.

    `agenda.collect` asks each writer it is HANDED for `agenda_items`; a faculty
    absent from `brain/mind_loop/loop.py`'s tuple is simply never asked, which
    reads as a faculty with no items rather than one that is off (311's own
    reason for subtracting rather than conditionally assembling).

    MUTATION IT REDS ON: leave `goals` out of the `writers` tuple -- every other
    arm in this file still passes, because they all call `agenda_items` directly.
    """
    from brain.mind_loop import loop as loop_mod

    source = (loop_mod.__file__ or "")
    assert source.startswith(ROOT), (source, ROOT)
    text = open(source, encoding="utf-8").read()
    #: BRIEF 369: `topics` replaced `loom` and `reverie` in the tuple; BRIEF
    #: 449 put `pursuit` after goals, and 456 `correspond` after it.
    assert ("topics,\n                                    expectation, goals, pursuit, "
            "correspond)") in text
    assert "if not self.config.goals:" in text
    assert "w is not goals" in text
    #: And the signature the collector calls it with.
    assert callable(goals.agenda_items)

    from brain.social.perform import GOAL_ORIGIN

    assert GOAL_ORIGIN == goals.ORIGIN


# ------------------------------------------------- 8. E1's offer stops


def test_E1_OFFERS_NOTHING_once_goals_is_REGISTERED(store):
    """Clause 5's last word, and `becoming.agenda_items`' own docstring:
    "E1's `intentions` offer STOPS once goals is registered, as its own
    docstring says it must".

    THE TEST OF TWO STATES IN ONE ARM, because only the PAIR says the condition
    is the registration: the same store, the same digest, offered twice.

    IT STOPS ON THE REGISTRATION AND NOT ON THE MODULE EXISTING. A goals faculty
    withheld by `BRAIN_MIND_GOALS=0` consumes nothing, and the pre-324 robot is
    the one where E1's offer is still the field's only reader -- so this is the
    one arm in the file whose subject existed before 324, and its mutation is
    inside `becoming`.

    MUTATION IT REDS ON: drop the `if goals_engine.registered(): return []`
    guard from `becoming.agenda_items` (two items are offered with goals
    registered, and the digest's `intentions` reach the agenda twice); or key
    the guard on the MODULE rather than the registry (the knob-off leg returns
    nothing and the pre-324 route is gone).
    """
    seed_digest(store, intentions=["get better at noticing when he is tired",
                                   "finish the window thread"])
    now = BASE

    #: UNREGISTERED: the offer is the field's only reader, exactly as before.
    nightly.unregister("goals")
    assert goals.registered() is False
    before = becoming.agenda_items(store, now=now, tz=TZ)
    assert len(before) == 2
    assert all(i.origin == "becoming" for i in before)

    #: REGISTERED: the faculty consumes the field and the offer stops.
    faculties.assemble()
    assert goals.registered() is True
    assert becoming.agenda_items(store, now=now, tz=TZ) == []


def test_the_corpus_GAP_CLAUSE_IS_GONE_and_the_real_list_is_read(store):
    """Clause 6: "`_corpus_goals` reads the real list and its gap clause goes".

    It reported "no goals engine in this slice (rules s12)" on every night since
    task 18, and the sentence was true: the slot was reserved and empty. With a
    writer, an absent row is an ABSENCE again -- a night before the first pass,
    or the knob off -- and the gap says WHICH, because "no goals yet" and "no
    engine" are different facts and a bare empty list is the zero that means
    absent.

    MUTATION IT REDS ON: restore the "no goals engine in this slice" literal
    (the first assertion reds); or return `{"goals": [], "gap": ""}` for an
    absent row (an absence reads as "no goals today").
    """
    absent = becoming._corpus_goals(store, TARGET, TZ)
    assert absent["goals"] == []
    assert "no goals engine in this slice" not in absent["gap"]
    assert absent["gap"] == "no goals row yet"

    state = goals.empty_state()
    goals.mint(state, title="Learn his kettle", now=BASE - DAY,
               next_step="listen tonight")
    goals.mint(state, title="Finish the window thread", now=BASE - 20 * DAY,
               next_step="read it on Friday")
    goals.decay_goals(state, BASE)
    goals.save(store, state, now=BASE)
    #: READ BACK OFF THE ROW, not off `mint`'s return: `decay_goals` rebuilds
    #: each goal dict, so the object the writer handed back is not the object
    #: the ladder moved -- and asserting on the stale one would pass whatever
    #: the ladder did.
    assert {g["id"]: g["status"] for g in goals.load(store)["goals"]} == {
        "learn his kettle": "active", "finish the window thread": "paused"}

    section = becoming._corpus_goals(store, TARGET, TZ)
    assert section["gap"] == ""
    #: ACTIVE AND PAUSED, which is s4.2 §6's own population ("to RECOGNISE
    #: goal-connected events" -- a paused goal's events still connect).
    assert set(section["goals"]) == {"Learn his kettle", "Finish the window thread"}
    #: AND IT REACHES THE PROMPT the comprehension is built from.
    rendered = becoming.render_corpus({"goals": section}, TARGET)
    assert "Working toward" in rendered and "Learn his kettle" in rendered


# ------------------------------------------------------------- 9. the console


def test_the_console_lists_ACTIVE_AND_ARCHIVED_goals(store):
    """Clause 6: "the console's view lists active and archived goals".

    `goals` was removed from the whitelist by task 112 B.5 with the right
    reason -- "a whitelisted name that can never fill is worse than a 404" --
    and it is back because it now names a writer. `interests` stays gone: its
    gap text still reads "no interests engine in this slice".

    MUTATION IT REDS ON: drop the `also` branch from `mind_domain` (the archived
    goal is missing and `total` is 1, not 2); or add the domain without `says`
    (a `KeyError` at the first request, which is that function's own guard); or
    whitelist `interests` too (the second assertion reds).
    """
    from brain.console import domain_views

    assert "goals" in domain_views.MIND_DOMAINS
    assert "goals" in domain_views.DOMAIN_NAMES
    assert "interests" not in domain_views.MIND_DOMAINS

    state = goals.empty_state()
    goals.mint(state, title="Learn his kettle", now=BASE - DAY,
               next_step="listen for the second click tonight")
    done = goals.mint(state, title="Write a playlist note", kind="project",
                      now=BASE - 2 * DAY, next_step="draft it")
    goals.apply_update(state, done, {
        "status": "done",
        "progress_note": "wrote memory/playlist_sunday_morning.md",
    }, now=BASE)
    goals.archive_closed(state, now=BASE)
    goals.save(store, state, now=BASE)

    page = domain_views.mind_domain(store, "goals", now=BASE)
    assert page["state_key"] == goals.STATE == "mind.goals"
    assert page["total"] == 2, page
    texts = {item["text"] for item in page["items"]}
    assert texts == {"Learn his kettle", "Write a playlist note"}
    #: THE STATUS IS ON THE ITEM, which is what lets a reader tell an active
    #: goal from a closed one without knowing which container it came from.
    by_text = {item["text"]: item for item in page["items"]}
    assert by_text["Learn his kettle"]["status"] == "active"
    assert by_text["Write a playlist note"]["status"] == "done"
    assert page["absent"] == {}, page["absent"]


# --------------------------------------------------- 10. the whole pass, once


def test_the_DONE_archives_and_nudges_through_5_1s_TWO_SHARED_HOOKS(store):
    """Clause 2: "`done` archives and nudges mood through the EXISTING route
    (5.1's two shared hooks, do not add a third)".

    THE HOOKS ARE CALLABLES THE CALLER SUPPLIES, which is the shape
    `curiosity.resolve` already takes: this faculty never opens
    `state.mind.mood` itself, so 5.1's "everything nudges mood through two
    shared hooks" stays true and there is no third route.

    MUTATION IT REDS ON: write `state.mind.mood` from `archive_closed` (a third
    hook; the recorded calls below would be empty while the mood moved); or
    nudge on an `abandoned` as well as a `done` (finishing and giving up would
    feel the same).
    """
    nudges: list[tuple] = []
    emotes: list[tuple] = []
    state = goals.empty_state()
    done = goals.mint(state, title="Write a playlist note", kind="project",
                      now=BASE - DAY, next_step="draft it")
    goals.apply_update(state, done, {
        "status": "done", "progress_note": "wrote memory/playlist.md for him",
    }, now=BASE)
    gave_up = goals.mint(state, title="Something else", now=BASE - DAY,
                         next_step="try it on Friday")
    goals.apply_update(state, gave_up, {"status": "abandoned"}, now=BASE)

    closed = goals.archive_closed(state, now=BASE,
                                  mood=lambda *a: nudges.append(a),
                                  emote=lambda *a: emotes.append(a))
    assert len(closed) == 2
    assert state["goals"] == []
    #: ONE NUDGE AND ONE EMOTE, for the `done` only, with s12's own numbers.
    assert len(nudges) == 1 and nudges[0][:2] == goals.DONE_NUDGE == (0.2, 0.1)
    assert "finished a goal" in nudges[0][2]
    assert emotes == [goals.DONE_EMOTE] == [("excited", 0.6)]

    #: AND A HOOK THAT RAISES NEVER COSTS THE CLOSE.
    state2 = goals.empty_state()
    goal = goals.mint(state2, title="A third", now=BASE, next_step="check it tomorrow")
    goals.apply_update(state2, goal, {"status": "done"}, now=BASE)
    assert len(goals.archive_closed(
        state2, now=BASE, mood=_boom, emote=_boom)) == 1
    assert state2["goals"] == []


def _boom(*_args):
    raise RuntimeError("a nudge that fails")


def test_the_pass_writes_a_LEDGER_ROW_of_counts_and_never_a_title(store):
    """One row per pass, and a goal's title never leaves the state row.

    `focus` is a BOOL on the row and not an id: the series answers "is there a
    focus" without this table becoming a second copy of the state, and a goal's
    title is the robot's own sentence about its direction.

    MUTATION IT REDS ON: put the focus ID or a title on the ledger payload (the
    last assertion reds); or write the row before the state (a reader comparing
    the two would see different passes' numbers).
    """
    seed_digest(store, intentions=["finish the window thread"])
    cite = seed_interest(store)
    gateway = Gateway({"new": [{"title": "Finish the window thread",
                               "next_step": "read it again on Friday", "cites": [cite]}]})
    goals.nightly(store, ctx(gateway, intentions=["finish the window thread"]), TARGET)

    rows = store.query("ledger", where={"source": goals.LEDGER_SOURCE}, limit=50)
    mine = [r["json"] for r in rows if r["json"].get("event") == goals.PASS_EVENT]
    assert len(mine) == 1, mine
    row = mine[0]
    assert row["minted"] == 1 and row["active"] == 1
    assert row["focus"] is True
    assert "window" not in str(row).lower(), row
