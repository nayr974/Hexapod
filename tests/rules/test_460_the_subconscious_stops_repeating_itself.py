"""BRIEF 460: the subconscious stops repeating itself.

From 457's first forty thoughts (the first present hour after its publish):
one sentence three times in 75 s at strength 6, fifteen connects at a flat 6
on one theme (each one an opening under 458), a `nothing` at strength 5, one
reply that was not JSON. Here:

1. THE GUARD AT EVERY STRENGTH: a thought overlapping one in the stream inside
   the window is filed `duplicate` whatever its strength or kind.
2. ONE CONNECT PER WANT: a `connect` whose `meets` already has a connect today
   is filed `met` (its stream line and nothing else) until that want's row
   changes -- raised, let pass, resolved, its text changed. An edge, no clock.
3. `nothing` is strength 0 in `validate`.
4. The prompt: one plain clause, never his words back, an earlier thought said
   again is `nothing`, a connect's strength is how closely it meets (3 to 9).
5. The non-JSON reply is counted on `/health.subconscious.bad_json`;
   `HEALTH_WRITES` is unchanged (a nested key).
6. The fixture holds five scenarios from the forty.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import json
import pathlib

import pytest
from mind.common import epoch

from mind import attention, curiosity

from .test_457_the_subconscious_notices import (
    Gateway,
    bench,
    rows,
    said,
    sc,
    seeded_now,
    sev,
    store,  # noqa: F401 - the fixture
    thought,
)

QUESTION = "what is the black box with the antenna on the shelf?"


def openings(store_) -> list[dict]:
    from brain.social import rows as social_rows

    return [r["json"] for r in store_.query("ledger", where={"source": social_rows.SOURCE},
                                            order="id")
            if r["json"].get("kind") == social_rows.OPENING_NOTICED]


async def one_pass(fac, store_, text: str) -> None:
    sev(store_, text)
    await fac.run()
    if fac._task is not None:
        await fac._task


# ------------------------------------------------- (1) the guard, any strength


def test_a_strength_6_repeat_inside_the_window_is_filed_duplicate(store):  # noqa: F811
    """WHAT REDS THIS (457): the guard filed only strength <= 3, so "he asks
    what's on my mind again; the cycle is broken" passed three times in 75 s."""
    mod = sc()
    now = seeded_now(store)
    ev = [mod.Event(mod.EV_SEV, "ledger", 1, "x", 0.7, now)]
    said_once = "he asks what's on my mind again; the cycle is broken"
    stream = [{"at": now - 75, "kind": "connect", "strength": 6, "thought": said_once}]
    for kind in ("connect", "notice", "feel", "wonder", "mull"):
        line = thought(kind, 6, text=said_once, meets="q1" if kind == "connect" else "")
        got = mod.filed_by_noise(mod.validate(line, meetable=["q1"]), ev, stream,
                                 now=now, only_strangers=False)
        assert (got.kind, got.filed) == ("nothing", "duplicate"), kind
    strong = mod.validate(thought("notice", 9, text=said_once))
    assert mod.filed_by_noise(strong, ev, stream, now=now,
                              only_strangers=False).filed == "duplicate"
    #: Outside the window it is a thought again; a different thought passes.
    old = [{**stream[0], "at": now - mod.DUP_WINDOW_S - 1}]
    assert mod.filed_by_noise(strong, ev, old, now=now, only_strangers=False).kind == "notice"
    other = mod.validate(thought("notice", 6, text="mug with a blue star in his hand"))
    assert mod.filed_by_noise(other, ev, stream, now=now, only_strangers=False).kind == "notice"


@pytest.mark.asyncio
async def test_a_repeat_through_a_pass_is_filed_and_opens_nothing(store):  # noqa: F811
    line = "he asks what's on my mind again; the cycle is broken"
    now = seeded_now(store)
    key = curiosity.add(store, "what is on his mind today?", now=now)["key"]
    fac, _gw, _box = bench(store, [])
    said(store, "what's on your mind")
    #: BRIEF 466 (2): a connect meets a want's id, never his turn.
    fac.mind.gateway.replies = [thought("connect", 6, text=line, meets=sc().want_id("q", key)),
                                thought("notice", 6, text=line)]
    await one_pass(fac, store, "Ryan looks at the robot")
    first = len(openings(store))
    assert first == 1, "the connect asks the gate"
    await one_pass(fac, store, "Ryan drinks from the mug")
    got = rows(store)
    assert [(r["kind"], r["filed"]) for r in got] == [("connect", None),
                                                      ("nothing", "duplicate")]
    assert len(openings(store)) == first


# ------------------------------------------------- (2) one connect per want


def _connect(text: str, meets: str, strength: int = 6) -> dict:
    return thought("connect", strength, text=text, meets=meets)


@pytest.mark.asyncio
async def test_a_second_connect_on_one_want_is_filed_met_until_the_wants_row_changes(
        store):  # noqa: F811
    """WHAT REDS THIS (457): eleven connects on one theme, each one an opening
    under 458 -- one want opened a dozen."""
    now = seeded_now(store)
    key = curiosity.add(store, QUESTION, now=now)["key"]
    fac, gw, _box = bench(store, [])
    q1 = sc().want_id("q", key)
    gw.replies = [_connect("the antenna box has a screen, he just woke it", q1),
                  _connect("its little screen glows green on the shelf now", q1)]
    await one_pass(fac, store, "Ryan takes the black box down from the shelf")
    state = fac._state()
    assert [w["ref"] for w in state["wants"] if w["id"] == q1] == [key]
    assert len(openings(store)) == 1, "the first connect asks the gate"
    await one_pass(fac, store, "Ryan turns the black box over in his hands")
    got = rows(store)
    assert [(r["kind"], r["filed"]) for r in got] == [("connect", None), ("nothing", "met")]
    assert got[1]["effect"] == {}, "a met connect writes its stream line and nothing else"
    assert len(openings(store)) == 1, "a met connect writes no opening"
    assert fac._state()["stream"][-1]["kind"] == "nothing"
    #: The want's row changes (resolved): a connect on it passes the guard.
    curiosity.resolve(store, key, "a radio", now=now)
    gw.replies = [_connect("the box he named a radio hums when he sets it down", q1)]
    #: BRIEF 468 (1): worded apart from the first two, which this visit has seen.
    await one_pass(fac, store, "Ryan puts the radio beside the keyboard")
    assert [(r["kind"], r["filed"]) for r in rows(store)][-1] == ("connect", None)


@pytest.mark.asyncio
async def test_a_connect_on_a_want_passes_again_once_the_first_was_raised(
        store):  # noqa: F811
    """The edge on a want: raised (the act on the connect's item). 460 wrote
    this on a turn of his; BRIEF 466 (2) admits want ids only."""
    now = seeded_now(store)
    key = curiosity.add(store, "where does he keep forgetting his coffee?", now=now)["key"]
    fac, gw, _box = bench(store, [])
    want = sc().want_id("q", key)
    gw.replies = [thought("connect", 6, text="the coffee he nearly forgot", touches="mug",
                          meets=want),
                  thought("connect", 6, text="green mug lifted to his mouth", touches="mug",
                          meets=want)]
    await one_pass(fac, store, "Ryan picks up the coffee mug")
    assert len(openings(store)) == 1
    #: BRIEF 468 (1): worded apart from the first, which this visit has seen.
    await one_pass(fac, store, "he drinks, the green cup at his lips")
    assert [r["filed"] for r in rows(store)] == [None, "met"]
    assert len(openings(store)) == 1
    #: The gate acted on the first connect's item: raised.
    first = rows(store)[0]
    ref = first["effect"]["attention"]["agenda_ref"]
    (item_at,) = [epoch(r["ts"]) for r in store.query("ledger", order="id desc", limit=1)]
    attention.note_act(store, agenda_id=_ident_for(store, ref), now=float(item_at))
    gw.replies = [thought("connect", 6, text="cold coffee poured into the plant pot",
                          touches="mug", meets=want)]
    await one_pass(fac, store, "Ryan pours the mug into the plant pot")
    assert [r["filed"] for r in rows(store)] == [None, "met", None]
    assert len(openings(store)) == 2


def _ident_for(store_, ref: str) -> str:
    from mind.candidates import ref_for

    from mind import agenda

    for item in agenda.load(store_).get("items") or ():
        ident = str(item.get("id") or "")
        if ref_for(ident) == ref:
            return ident
    raise AssertionError(f"no agenda item for {ref}")


# ------------------------------------------------- (3) nothing is 0


def test_a_nothing_with_strength_5_validates_to_0():
    """WHAT REDS THIS (457): "a stranger in the room; the loop breaks" was a
    `nothing` at strength 5."""
    mod = sc()
    got = mod.validate(thought("nothing", 5, text="a stranger in the room; the loop breaks"))
    assert (got.kind, got.strength) == ("nothing", 0)
    assert mod.validate(thought("notice", 5)).strength == 5


# ------------------------------------------------- (4) the prompt


def test_the_prompt_asks_for_one_plain_clause_and_never_his_words_back():
    mod = sc()
    text = mod.load_prompt(str(pathlib.Path(__file__).resolve().parents[2] / "prompts"))
    flat = " ".join(text.split())
    assert "one clause" in flat
    assert "never restate what he just said" in flat.lower()
    assert "a thought that says what one of them said is `nothing`" in flat
    assert "`connect` strength is how closely the change meets the want, 3 to 9" in flat
    assert "Only `nothing` is tied: it is 0." in flat
    #: Every example is one clause: no second clause after a semicolon.
    examples = flat.split("EXAMPLES.", 1)[1]
    lines = [json.loads(m) for m in _json_lines(text.split("EXAMPLES.", 1)[1])]
    assert lines and all(";" not in line["thought"] for line in lines), \
        [line["thought"] for line in lines if ";" in line["thought"]]
    assert all(line["strength"] == 0 for line in lines if line["kind"] == "nothing")
    assert examples


def _json_lines(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        for start in ("{", "CORRECT: {", "BAD: {"):
            if line.startswith(start):
                out.append(line[len(start) - 1:])
        if "CORRECT: {" in line and not line.startswith("CORRECT"):
            out.append(line[line.index("CORRECT: {") + len("CORRECT: "):])
    return out


# ------------------------------------------------- (5) bad_json by cause


@pytest.mark.asyncio
async def test_a_reply_that_is_not_json_is_counted_by_cause(store):  # noqa: F811
    from brain.gateway import BadJson

    from brain import row_keys

    class Bad(Gateway):
        async def complete_json(self, req):
            self.calls.append(req)
            raise BadJson("tier b: reply is not JSON (Expecting value)", raw="he is")

    fac, _gw, _box = bench(store, [])
    fac.mind.gateway = Bad([])
    await one_pass(fac, store, "Ryan yawns wide")
    got = fac.health()
    assert got["bad_json"] == 1
    assert set(got) == sc().HEALTH_KEYS and "bad_json" in sc().HEALTH_KEYS
    assert sc().health(None)["bad_json"] == 0
    assert "bad_json" not in row_keys.HEALTH_WRITES and "subconscious" in row_keys.HEALTH_WRITES
    assert rows(store) == [], "a reply that was not JSON writes no thought"


# ------------------------------------------------- (6) the fixture


def test_the_fixture_holds_five_scenarios_from_the_forty():
    path = (pathlib.Path(__file__).resolve().parents[1] / "fixtures"
            / "subconscious_scenarios.json")
    scenarios = {s["id"]: s for s in json.loads(path.read_text(encoding="utf-8"))}
    for sid, kinds in (("repeated_connect", {"nothing"}),
                       ("restated_question", {"nothing"}),
                       ("second_clause_flourish", {"notice", "feel"}),
                       ("nothing_at_five", {"nothing"}),
                       ("blue_star_mug", {"notice"})):
        assert sid in scenarios, sid
        assert set(scenarios[sid]["expect_kind"]) == kinds, sid
    assert scenarios["nothing_at_five"]["expect_strength_range"] == [0, 0]
