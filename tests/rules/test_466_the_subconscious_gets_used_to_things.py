"""BRIEF 466: the subconscious gets used to things, and thinks more than captions.

From 460's forty thoughts (one man eating lunch, forty passes in ten minutes,
started by the vision's name for his food changing; 17 `nothing`, no `feel`,
`wonder` or `mull`) and 457's meets read (13 of 15 connects met a TURN, not a
want). Here:

1. HABITUATION, no clock: the salience a change needs rises with each pass of
   its event kind that ended `nothing` or filed, and falls back on a pass of
   that kind at strength 5 or more, or when the kind was absent and returns.
   `/health.subconscious.bar` shows the bar per kind. A change in the food's
   or object's NAME alone is not a change (`scene_key`).
2. STABLE WANT IDS from the want's row; `meets` admits want ids only.
3. STRANGERS only when no named person is present (459's rule (4)).
4. A filed thought is strength 0 and keeps the model's number as `was`.
5. The prompt: not a camera; what the change is TO THE ROBOT.
6. The fixture holds the lunch.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import json
import pathlib

import pytest
from mind.common import iso

from mind import curiosity

from .test_457_the_subconscious_notices import (
    bench,
    rows,
    said,
    sc,
    seeded_now,
    sev,
    store,  # noqa: F401 - the fixture
    thought,
)

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests" / "fixtures" / "subconscious_scenarios.json"


async def one_pass(fac, store_, text: str, salience: float = 0.7) -> None:
    sev(store_, text, salience=salience)
    await fac.run()
    if fac._task is not None:
        await fac._task


# ------------------------------------------------------- (1) habituation


@pytest.mark.asyncio
async def test_five_nothing_passes_of_one_kind_raise_its_bar_and_a_strength_5_lowers_it(
        store):  # noqa: F811
    """WHAT REDS THIS (460's forty): every change of caption started a pass at
    the same bar however many passes before it had ended `nothing`."""
    mod = sc()
    fac, gw, _box = bench(store, [])
    base = fac.bar(mod.EV_SEV)
    for doing in ("types at the keyboard", "reads the screen", "stretches his arms",
                  "scratches his head", "leans on one elbow"):
        await one_pass(fac, store, f"Ryan {doing}")
    assert len(gw.calls) == 5
    raised = fac.bar(mod.EV_SEV)
    assert raised >= base + 5 * mod.HABIT_STEP - 1e-9
    assert fac.bar(mod.EV_LOOK) == base, "another kind's bar is its own"
    assert fac.health()["bar"][mod.EV_SEV] == pytest.approx(raised)
    #: Under the raised bar a weak change of that kind starts nothing.
    await one_pass(fac, store, "Ryan taps the desk", salience=raised - 0.05)
    assert len(gw.calls) == 5
    #: A strength-5 thought of that kind brings the bar back down.
    gw.replies = [thought("notice", 5, text="a red bottle shaken over the bowl")]
    await one_pass(fac, store, "Ryan shakes a red bottle over the bowl", salience=0.95)
    assert len(gw.calls) == 6
    assert fac.bar(mod.EV_SEV) == base


@pytest.mark.asyncio
async def test_a_filed_pass_raises_the_bar_and_an_absent_kind_returns_at_the_base(
        store):  # noqa: F811
    mod = sc()
    fac, gw, _box = bench(store, [])
    base = fac.bar(mod.EV_SEV)
    line = "he keeps eating at the desk"
    gw.replies = [thought("notice", 6, text=line), thought("notice", 6, text=line)]
    await one_pass(fac, store, "Ryan types at the keyboard")
    assert fac.bar(mod.EV_SEV) == base, "a strength-6 notice is no habit"
    await one_pass(fac, store, "Ryan reads the screen")
    assert rows(store)[-1]["filed"] == "duplicate"
    assert fac.bar(mod.EV_SEV) == pytest.approx(base + mod.HABIT_STEP)
    #: A pass with no camera row in it: the camera's kind was absent.
    said(store, "what time is it")
    await fac.run()
    await fac._task
    #: It returns: the edge brings its bar back to the base.
    assert fac.bar(mod.EV_SEV) == base


@pytest.mark.asyncio
async def test_a_food_name_change_alone_starts_no_pass(store):  # noqa: F811
    """WHAT REDS THIS (460's forty): pizza, taco, sandwich, bagel, cereal --
    each new name read as a change and started a pass."""
    mod = sc()
    fac, gw, _box = bench(store, [])
    await one_pass(fac, store, "Ryan eats a slice of pizza while wearing headphones")
    assert len(gw.calls) == 1
    for food in ("a taco", "a sandwich", "a bagel", "cereal"):
        await one_pass(fac, store, f"Ryan eats {food} while wearing headphones")
    assert len(gw.calls) == 1, "a food's name changing is no change"
    await one_pass(fac, store, "Ryan shakes a red bottle over the bowl")
    assert len(gw.calls) == 2, "a different doing is a change"
    #: The HERE line's doing, too, and the people stay in the key.
    a = mod.scene_key("HERE\n- Ryan, 10m, at the desk, eating a bagel")
    b = mod.scene_key("HERE\n- Ryan, 10m, at the desk, eating cereal")
    assert a == b
    assert a != mod.scene_key("HERE\n- Allison, 10m, at the desk, eating cereal")
    assert a != mod.scene_key("HERE\n- Ryan, 10m, at the desk, typing")


# ------------------------------------------------------ (2) stable want ids


def test_a_want_keeps_its_id_across_passes_when_others_come_before_it(store):  # noqa: F811
    """WHAT REDS THIS (460): ids were positional, `q1` the first question of
    the pass, so a new question ahead of it renumbered it."""
    mod = sc()
    now = seeded_now(store)
    first = curiosity.add(store, "what is the black box with the antenna?", now=now)["key"]
    def questions() -> dict[str, str]:
        return {w["ref"]: w["id"] for w in mod.build_wants(store, now)
                if w["line"].startswith("question:")}

    before = questions()
    curiosity.add(store, "who sent him the parcel by the door?", now=now, salience=0.99)
    after = questions()
    assert len(after) == 2
    assert after[first] == before[first] == mod.want_id("q", first)
    assert len(set(after.values())) == 2
    assert all(not i.startswith("t") for i in after.values()), "t<id> is a turn id"


@pytest.mark.asyncio
async def test_a_turn_id_in_meets_is_refused_and_a_want_id_is_admitted(store):  # noqa: F811
    """WHAT REDS THIS (457's meets read): 13 of 15 connects met one of his
    turns, not a want."""
    mod = sc()
    now = seeded_now(store)
    key = curiosity.add(store, "what is the black box with the antenna?", now=now)["key"]
    fac, gw, _box = bench(store, [])
    turn = said(store, "I keep forgetting my coffee")
    gw.replies = [thought("connect", 6, text="the coffee he nearly forgot", touches="mug",
                          meets=f"t{turn}"),
                  thought("connect", 6, text="the antenna box has a screen", meets=
                          mod.want_id("q", key))]
    sev(store, "Ryan picks up the coffee mug")
    await fac.run()
    await fac._task
    await one_pass(fac, store, "Ryan takes the black box down from the shelf")
    got = rows(store)
    assert [(r["kind"], r["meets"]) for r in got] == [("nothing", ""),
                                                      ("connect", mod.want_id("q", key))]
    assert mod.validate(thought("connect", meets="t41"), meetable=["t41"]).kind == "nothing"


# ------------------------------------------------------------ (3) strangers


def _room(store_, now: float, *, names, unknowns: int, roster) -> None:
    store_.set("state", "room_now", {"json": {
        "ts": iso(now), "camera_ok": True, "people": len(names), "names": list(names),
        "unknowns": unknowns, "roster": roster}}, writer="test")


@pytest.mark.asyncio
async def test_an_unnamed_face_beside_a_named_person_files_nothing(store):  # noqa: F811
    """WHAT REDS THIS (460's forty): "Ryan leans in close, looking right at me"
    was filed `stranger` -- the anon id beside him was his own face."""
    fac, gw, box = bench(store, [thought("notice", 6, text="Ryan leans in close, "
                                         "looking right at me", touches="Ryan")])
    _room(store, box[0], names=[], unknowns=1, roster=[
        {"key": "id:Ryan", "identity": "Ryan", "in_view": True},
        {"key": "anon:7", "identity": None, "in_view": True}])
    await one_pass(fac, store, "a man leans in close to the camera")
    (got,) = rows(store)
    assert (got["kind"], got["filed"]) == ("notice", None)


@pytest.mark.asyncio
async def test_only_strangers_still_files_a_notice(store):  # noqa: F811
    fac, gw, box = bench(store, [thought("notice", 6, text="a man in a grey jacket")])
    _room(store, box[0], names=[], unknowns=1, roster=[
        {"key": "anon:7", "identity": None, "in_view": True},
        {"key": "id:Ryan", "identity": "Ryan", "in_view": False}])
    await one_pass(fac, store, "a man in a grey jacket stands by the desk")
    (got,) = rows(store)
    assert (got["kind"], got["filed"]) == ("nothing", "stranger")


# ---------------------------------------------------- (4) filed is strength 0


def test_a_filed_thought_is_strength_0_and_keeps_the_models_number_as_was(store):  # noqa: F811
    """WHAT REDS THIS (460's forty): a filed row kept its strength, one at 8."""
    mod = sc()
    now = seeded_now(store)
    ev = [mod.Event(mod.EV_SEV, "ledger", 1, "x", 0.7, now)]
    line = "he is eating lunch at the desk again"
    stream = [{"at": now - 30, "kind": "notice", "strength": 6, "thought": line}]
    got = mod.filed_by_noise(mod.validate(thought("notice", 8, text=line)), ev, stream,
                             now=now, only_strangers=False)
    assert (got.kind, got.filed, got.strength, got.was) == ("nothing", "duplicate", 0, 8)
    stranger = mod.filed_by_noise(mod.validate(thought("notice", 7, text="a man")), ev, [],
                                  now=now, only_strangers=True)
    assert (stranger.strength, stranger.was) == (0, 7)


@pytest.mark.asyncio
async def test_the_filed_row_carries_was(store):  # noqa: F811
    line = "he is eating lunch at the desk again"
    fac, gw, _box = bench(store, [thought("notice", 6, text=line),
                                  thought("notice", 8, text=line)])
    await one_pass(fac, store, "Ryan eats at the desk")
    await one_pass(fac, store, "Ryan reads the screen")
    got = rows(store)
    assert [(r["kind"], r["strength"], r.get("was")) for r in got] == [
        ("notice", 6, None), ("nothing", 0, 8)]
    assert fac._state()["stream"][-1]["strength"] == 0


# --------------------------------------------------------- (5) the prompt


def test_the_prompt_is_not_a_camera_and_asks_what_the_change_is_to_the_robot():
    mod = sc()
    flat = " ".join(mod.load_prompt(str(REPO / "prompts")).split())
    assert "YOU ARE NOT A CAMERA" in flat
    assert "a caption of what he is doing is `nothing` unless it is new today" in flat
    assert "what the change is TO YOU" in flat
    assert "what is in the red bottle" in flat
    #: `meets` takes a want's id only.
    assert "the HE SAID turn id" not in flat
    assert '"meets": "t' not in flat
    #: Three worked lines from the forty.
    for line in ("he eats cereal while wearing headphones",
                 "a red bottle shaken over his bowl",
                 "Ryan leans in close, looking right at me"):
        assert line in flat, line


# --------------------------------------------------------- (6) the fixture


def test_the_fixture_holds_the_lunch():
    mod = sc()
    scenarios = {s["id"]: s for s in json.loads(FIXTURE.read_text("utf-8"))}
    lunch = scenarios["lunch_label_churn"]
    assert len(lunch["sequence"]) == 10
    assert lunch["expect_non_nothing_max"] <= 2
    #: The code holds it: ten churned names, at most two scenes.
    keys = {mod.scene_key(block) for block in lunch["sequence"]}
    assert len(keys) <= 2, keys
    bottle = scenarios["red_bottle"]
    assert bottle["expect_kind"] == ["wonder"]
    assert "red bottle" in bottle["changed"]
    #: No scenario's connect meets a turn any more.
    for s in scenarios.values():
        if "connect" in s["expect_kind"]:
            assert not str(s.get("expect_meets", "")).startswith("t"), s["id"]
