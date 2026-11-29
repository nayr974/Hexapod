"""BRIEF 453: the gate's two dead parts, and the refusal row that hid them.

From the initiative read's map item 4 (decision 170): the gate was built with
three parts production never reached.

  (1) `MomentTask._decide` passed no `muted` and no `unmuted_at` to
      `Gate.decide`, so the 10.0 damper for 1800 s after an unmute never
      fired. It now reads them from the console's mute state (`state.mute`,
      the one row `body.mute.MuteSwitch` writes).
  (2) The production Gate was built with no rng, so `welcome` was always the
      prior's mean 0.5 and epsilon never fired. `moment.gate_rng()` seeds a
      `random.Random` from the clock at boot; a test passes a seed.
  (3) A `social.initiate` row that refused carried an empty `refused` dict in
      all 4,870 live rows: `_decide` returned None on every refusal, so the
      occasion loop never counted one. The keys are `rows.GATE_REFUSALS`,
      asserted equal to the reasons `Gate._refuse` can return.

Every instant is derived from a row this file seeds (a ledger row's or the
mute row's own store stamp); there is no date literal here. Every store is a
real `Store` under tmp_path; every rng is seeded.
"""

from __future__ import annotations

import ast
import inspect
import pathlib

import pytest
from brain.body.mute import SOURCE_CONSOLE, MuteSwitch
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store
from mind.candidates import Candidate
from mind.common import epoch, iso

from .test_social_initiate import _Answerer, _Rest, latest_initiate

WHO = "id:Ryan"
REPO = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-453.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.453.seed"}},
                 writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


def unmuted_wall(store) -> float:
    """Unmute through the one writer and return the mute row's own stamp."""
    switch = MuteSwitch(store, broadcast=lambda frame, session=None: 0,
                        writer="brain.console")
    switch.set(True, source=SOURCE_CONSOLE)
    switch.set(False, source=SOURCE_CONSOLE)
    row = store.get("state", "mute")
    at = epoch((row or {}).get("updated_at"))
    assert at is not None and row["json"] is False
    return float(at)


class _Clocks:
    """One monotonic and one wall clock that move together."""

    def __init__(self, wall: float) -> None:
        self.mono = 1000.0
        self.wall0 = wall

    def clock(self) -> float:
        return self.mono

    def wall(self) -> float:
        return self.wall0 + self.mono - 1000.0


def build(store, clocks: _Clocks, *, rng=None):
    """The task as the app builds it, on these clocks."""
    moment = moment_mod.Moment(store, rest=_Rest(0.0), clock=clocks.clock,
                               wall=clocks.wall)
    gate = moment_mod.Gate(store, moment, clock=clocks.clock, wall=clocks.wall, rng=rng)
    task = moment_mod.MomentTask(store, moment, answerer=_Answerer(answers=False),
                                 gate=gate, clock=clocks.clock)
    return moment, gate, task


class _Seen:
    """Wraps the real `Gate.decide` and keeps every decision it returned."""

    def __init__(self, gate) -> None:
        self.decisions: list[dict] = []
        self._decide = gate.decide
        gate.decide = self

    def __call__(self, *args, **kwargs):
        out = self._decide(*args, **kwargs)
        self.decisions.append(out)
        return out


def a_want(value: float = 4.0) -> Candidate:
    return Candidate(source="curiosity", target=WHO, value=value, lowest_rung=2,
                     why="q453")


# ------------------------------------------------ (1) the post-unmute damper


def test_a_decide_just_after_an_unmute_carries_the_damper(store):
    """WHAT REDS THIS (pre-453): `_decide` passed no `unmuted_at`, so the
    gate's damper arm was unreachable from production."""
    clocks = _Clocks(unmuted_wall(store) + 60.0)
    _m, gate, task = build(store, clocks)
    seen = _Seen(gate)
    task._decide(a_want(), episode="e1", present=[WHO], opening=None, speaking=False)
    (decision,) = seen.decisions
    assert decision["damper_why"] == "post_unmute"
    assert decision["dampers"] == pytest.approx(moment_mod.post_unmute_damper(60.0), abs=1e-3)


def test_a_decide_long_after_an_unmute_carries_no_damper(store):
    """695: the damper fades (no window); twenty half-lives on it is gone."""
    clocks = _Clocks(unmuted_wall(store) + 20 * moment_mod.POST_UNMUTE_HL_S)
    _m, gate, task = build(store, clocks)
    seen = _Seen(gate)
    task._decide(a_want(), episode="e1", present=[WHO], opening=None, speaking=False)
    (decision,) = seen.decisions
    assert decision["damper_why"] == "" and decision["dampers"] == 0.0


def test_a_decide_while_muted_carries_the_muted_damper(store):
    unmuted = unmuted_wall(store)
    MuteSwitch(store, broadcast=lambda frame, session=None: 0,
               writer="brain.console").set(True, source=SOURCE_CONSOLE)
    clocks = _Clocks(unmuted + 60.0)
    _m, gate, task = build(store, clocks)
    seen = _Seen(gate)
    task._decide(a_want(), episode="e1", present=[WHO], opening=None, speaking=False)
    assert seen.decisions[0]["damper_why"] == "muted"


def test_no_mute_row_is_no_damper(store):
    clocks = _Clocks(seeded_wall(store))
    _m, gate, task = build(store, clocks)
    seen = _Seen(gate)
    task._decide(a_want(), episode="e1", present=[WHO], opening=None, speaking=False)
    assert seen.decisions[0]["damper_why"] == ""


# ------------------------------------------------ (2) the rng: welcome and epsilon


def _welcome(store, clocks, seed: int) -> float:
    _m, gate, _t = build(store, clocks, rng=moment_mod.gate_rng(seed))
    return float(gate.decide(a_want(), episode="e1", present=[WHO])["welcome"])


def test_two_seeds_draw_different_welcomes_and_one_seed_draws_the_same(store):
    """WHAT REDS THIS (pre-453): no `gate_rng`, and the production gate had no
    rng at all, so every welcome was the prior's mean."""
    clocks = _Clocks(seeded_wall(store))
    one, again, other = (_welcome(store, clocks, 1), _welcome(store, clocks, 1),
                         _welcome(store, clocks, 2))
    assert one == again
    assert one != other
    assert 0.5 not in (one, other)


def test_the_unseeded_production_rng_draws_and_differs_per_boot():
    a, b = moment_mod.gate_rng(), moment_mod.gate_rng()
    assert [a.random() for _ in range(4)] != [b.random() for _ in range(4)]


def test_epsilon_fires_over_1000_seeded_draws_at_its_rate(store):
    """1,000 people each refused on cost once in one day: each spends its one
    exploration, and 0.05 of them fire, within four binomial deviations."""
    clocks = _Clocks(seeded_wall(store))
    _m, gate, _t = build(store, clocks, rng=moment_mod.gate_rng(453))
    n = 1000
    fired = 0
    for i in range(n):
        who = f"id:p{i}"
        d = gate.decide(Candidate(source="curiosity", target=who, value=0.5,
                                  lowest_rung=2, why="q"),
                        episode=f"e{i}", present=[who])
        assert d["why"] in ("cost", "posterior", "epsilon"), d["why"]
        fired += bool(d["epsilon"])
    p = moment_mod.EPSILON_PER_PERSON_DAY
    sd = (n * p * (1.0 - p)) ** 0.5
    assert abs(fired - n * p) <= 4.0 * sd, fired


def test_the_production_gate_is_built_with_the_seeded_rng():
    """`app.py`'s one `Gate(` call passes `rng=gate_rng()`, by AST."""
    tree = ast.parse((REPO / "brain/src/brain/app.py").read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Name) and n.func.id == "Gate"]
    assert len(calls) == 1
    rng = [k.value for k in calls[0].keywords if k.arg == "rng"]
    assert rng and isinstance(rng[0], ast.Call) and getattr(
        rng[0].func, "id", None) == "gate_rng"


# ------------------------------------------------ (3) the refusal row


def _arm(store, wall: float, n: int) -> None:
    from mind import residents

    for i, q in enumerate(("why does the kettle click",
                           "what is the plant by the window")[:n]):
        residents.arm_curiosity(store, now=wall, faculty="loom", kind="loom",
                                arm_id=f"loom-{i}", question=q,
                                watch_terms=[q.split()[-1]], refractory_s=10800.0)


def _room(store, wall: float) -> None:
    person = scene_mod.scene_person(
        who=WHO, identity=rows.IDENTITY_NAMED, since_s=40.0, bearing_deg=-5.0,
        attentive=True, attentive_since_s=0.5, absence_before_s=None)
    conversation = scene_mod.conversation_block(
        runs_in_flight=0, speaking=False, onset_busy=False,
        since_last_turn_end_s=None, muted=False)
    row = scene_mod.scene_row(people=[person], conversation=conversation,
                              ts=iso(wall), activity="desk", interruptible=0.9)
    store.set("state", rows.SCENE_STATE, {"json": row}, writer="brain.social.scene")
    opening = scene_mod.opening_row(kind=rows.OPENING_ATTENTIVE, strength=0.8,
                                    detector="attentive_hold",
                                    window_s=rows.ATTENTIVE_HELD_S, who=WHO,
                                    ts=iso(wall))
    store.append("ledger", {"source": rows.SOURCE, "json": opening},
                 writer="brain.social.scene")


def test_a_refusal_row_names_the_reason(store):
    """Two untargeted curiosities at one opening: the first acts and the
    second is refused (`acted_this_episode`; since 505 `cost`, held by it).
    WHAT REDS THIS (pre-453): the row's
    `refused` was `{}` and `decided` counted only the act."""
    wall = seeded_wall(store)
    clocks = _Clocks(wall)
    _m, _gate, task = build(store, clocks)
    _arm(store, wall, 2)
    _room(store, wall)
    task.tick()
    row = latest_initiate(store)
    #: BRIEF 505 (2): the second is priced out by the first's act this
    #: episode (`cost`, the term named in `held_by`), no longer a rule.
    assert row["refused"] == {"cost": 1}, row["refused"]
    assert row["held_by"] == {moment_mod.EPISODE_HELD_BY: 1}, row["held_by"]
    assert row["decided"] == 2
    assert set(row["refused"]) <= set(rows.GATE_REFUSALS)
    assert set(row) == set(rows.INITIATE_KEYS)


def test_the_initiate_row_carries_the_drawn_welcome(store):
    wall = seeded_wall(store)
    clocks = _Clocks(wall)
    _m, _gate, task = build(store, clocks, rng=moment_mod.gate_rng(7))
    _arm(store, wall, 1)
    _room(store, wall)
    task.tick()
    row = latest_initiate(store)
    assert len(row["welcome"]) == row["decided"] == 1
    assert 0.0 < row["welcome"][0] < 1.0 and row["welcome"][0] != 0.5


def test_the_declared_refusals_equal_what_the_gate_can_return():
    """`rows.GATE_REFUSALS` is the schema of `refused`'s keys, asserted equal
    to every `return` in `Gate._refuse` (a literal, or `empty_bid`'s name)."""
    from brain.social import empty_bid

    src = inspect.getsource(moment_mod.Gate._refuse)
    tree = ast.parse(src.replace("\n    ", "\n").lstrip())
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Return) and node.value is not None:
            for leaf in ast.walk(node.value):
                if isinstance(leaf, ast.Constant) and isinstance(leaf.value, str):
                    found.add(leaf.value)
                elif isinstance(leaf, ast.Attribute):
                    found.add(getattr(empty_bid, leaf.attr))
    assert found == set(rows.GATE_REFUSALS)


# ------------------------------------------------ (4) the INSTEAD menu is true to the rungs

#: The words a menu line may use for each part a rung is composed of
#: (`bid.compose`'s frame types). A line names a part iff the rung has it.
_PART_WORDS = {
    rows.ACT_GLANCE: ("glance", "look"),
    "emotion": ("feel", "curious"),
    "sfx": ("sound", "tick"),
}


def _instead_menu() -> dict[int, str]:
    """`l4.WORDS_FRAME`'s INSTEAD menu, parsed: rung -> its line's words."""
    import re

    from brain.social import l4

    seg = l4.WORDS_FRAME.split("fits better -- ", 1)[1].split(".\n", 1)[0]
    found = re.findall(r"(?:^|, )(\d) (.*?)(?=, \d |$)", seg)
    return {int(n): text for n, text in found}


def test_each_instead_line_names_exactly_its_rungs_parts():
    """WHAT REDS THIS (pre-453): line 1 offered "a glance with your antennas
    up" (rung 1 is an emotion, no glance), line 2 "a short sound" (rung 2 is a
    glance, an emotion and a tick), line 3 "a look" (rung 3 has no glance)."""
    from brain.social import bid as bid_mod

    menu = _instead_menu()
    assert sorted(menu) == [rows.RUNG_GLANCE, rows.RUNG_EMOTION, rows.RUNG_COMPOSED,
                            rows.RUNG_VALENCE]
    for rung, text in menu.items():
        parts, _render = bid_mod.compose(rung, valence=1.0, beeps=True)
        for part, words in _PART_WORDS.items():
            named = any(w in text.lower() for w in words)
            assert named == (part in parts), (rung, text, part, parts)


# ------------------------------------------------ 459's quiet, counted under its own name

#: Between the first heavy blink and full sleep: `quiet` and not `asleep`.
_DOZING = 0.6


def _declined(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == rows.INITIATE
            and r["json"].get("kind") == rows.INITIATE_KIND_DECLINED]


def _dozing_task(store, depth: float):
    wall = seeded_wall(store)
    clocks = _Clocks(wall)
    moment = moment_mod.Moment(store, rest=_Rest(depth), clock=clocks.clock,
                               wall=clocks.wall)
    assert moment.quiet() is True
    gate = moment_mod.Gate(store, moment, clock=clocks.clock, wall=clocks.wall)
    task = moment_mod.MomentTask(store, moment, answerer=_Answerer(answers=False),
                                 gate=gate, clock=clocks.clock)
    _arm(store, wall, 1)
    _room(store, wall)
    return moment, task


def test_a_quiet_occasion_is_declined_as_quiet_and_not_as_asleep(store):
    """WHAT REDS THIS (pre-453, post-459): the drain shuts on `quiet()` and
    the row said `asleep` across the whole band from depth 0.3 to 1.0."""
    moment, task = _dozing_task(store, _DOZING)
    assert moment.asleep() is False
    task.tick()
    (row,) = _declined(store)
    assert row["why"] == rows.DECLINE_QUIET == "quiet"
    assert row["refused"] == {} and row["decided"] == 0
    assert rows.DECLINE_QUIET in rows.DECLINE_REASONS


def test_full_sleep_is_still_declined_as_asleep(store):
    moment, task = _dozing_task(store, 1.0)
    assert moment.asleep() is True
    task.tick()
    (row,) = _declined(store)
    assert row["why"] == rows.DECLINE_ASLEEP


def test_a_quiet_answerer_counts_its_decline_by_reason(store):
    """WHAT REDS THIS (pre-453): `Answerer.answer` refused on `quiet()` and
    counted only the bare `declined`, so no census could say why."""
    from brain.social import bid as bid_mod

    wall = seeded_wall(store)
    moment = moment_mod.Moment(store, rest=_Rest(_DOZING), clock=lambda: wall,
                               wall=lambda: wall)
    ans = bid_mod.Answerer(store, moment, session_id="bench-453",
                           clock=lambda: wall, wall=lambda: wall)
    opening = scene_mod.opening_row(kind=rows.OPENING_ATTENTIVE, strength=0.8,
                                    detector="attentive_hold",
                                    window_s=rows.ATTENTIVE_HELD_S, who=WHO,
                                    ts=iso(wall))
    assert ans.answer(opening) is None
    assert ans.declined_by == {rows.DECLINE_QUIET: 1}
