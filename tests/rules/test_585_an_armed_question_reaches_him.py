"""BRIEF 585: an armed question reaches him.

One armed question followed from its row to the social decider. The row is
armed (`curiosity.add`, origin `page`, route `asked`); `pursuit.agenda_items`
offers it as ONE agenda item of origin `curiosity` at every collect; the
agenda is "the only path from wanting to speech" (personality.md 3.4), and
the decider spends what `agenda.due` hands it at a full occasion.

THE STEP WHERE IT BROKE, live 11-20 to 11-22: `agenda.add`'s cap. Since 505 an
item kept until told (a goal's finding) "goes last", and the cap of 24 counted
those findings. From 2026-11-21T02:41Z the list held 25, then up to 34
findings and nothing else, so every other item -- the question's included --
was the oldest non-finding at its own `add` and was cut in the write that
added it: `agenda.created` for the same curiosity ref six times an hour from
11-20 22:00Z (231 rows since 11-20), and no curiosity item raised after
11-20 19:14Z. The fix: the cap bounds the items that can age out, and a
finding (bounded by its own goal: one item per goal, `add`'s replacement) is
not counted against it. No counter, timer or cap is added.

Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store

from mind import agenda, curiosity, pages, pursuit
from tests.rules import pages_harness as H
from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now

WHO = "id:Ryan"
DAY = 86400.0
QUESTION = "To ask him about the common land card: which card it is"
#: The findings that filled the old cap of 24 (BRIEF 589 removed `agenda.CAP`).
FINDINGS = 24


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-585.db") as handle:
        #: BRIEF 740 (3): a cold ask is now 5.0 x consequence, asked rarely
        #: and by pressure (planning's ruling 3). What this file tests is the
        #: question's route and its hold, not that price, so the console's
        #: setting puts the ask back at the table's 9.0 it was written against.
        handle.set("knobs", "price.cold_ask", {"value": 9.0}, writer="test")
        yield handle


def _task(store, wall: float):
    """The task as the app builds it (`test_455`'s `_gated_task`), awake."""
    from tests.rules.test_social_initiate import _Answerer

    moment = moment_mod.Moment(store, rest=None, clock=lambda: 1000.0, wall=lambda: wall)
    gate = moment_mod.Gate(store, moment, clock=lambda: 1000.0, wall=lambda: wall,
                           rng=None)
    task = moment_mod.MomentTask(store, moment, answerer=_Answerer(), gate=gate,
                                 clock=lambda: 1000.0)
    return task


def _findings_fill_the_agenda(store, at: float) -> None:
    """The live 11-21/22 agenda: `FINDINGS` goal findings kept until told,
    each a quiet want, all older than the question."""
    state = agenda.load(store, now=at)
    for i in range(FINDINGS):
        agenda.add(state, agenda.Item(
            subject=f"found {i} about the sleeve brand number {i}", origin="goal",
            value_asked=1.0, until_told=f"mind.goals.findings_of:goal {i}",
            why=f"you looked something up for goal {i}"), now=at - 3600.0 + i)
    assert agenda.save(store, state)
    assert sum(1 for r in agenda.load(store, now=at)["items"]
               if agenda.kept_until_told(r)) == FINDINGS


def _past_his_quiet(store) -> float:
    """An instant past the decider's own quiet after his last turn
    (`moment.HIS_TURN_FADE_S`, the his-turn damper's fade), from a row seeded
    after every turn this file wrote."""
    return seeded_now(store) + moment_mod.HIS_TURN_FADE_S + 1.0


def _quiet_settled(task, opening_id: int) -> list[dict[str, Any]]:
    """He is present and awake, and has gone quiet past the decider's own quiet:
    the `quiet_settled` opening, a FULL occasion (personality.md 3.3)."""
    return task._initiate(
        scene={"people": [{"who": WHO, "attentive": False}]}, present=[WHO],
        speaking=False, answered=set(),
        openings=[(opening_id, {"event": rows.OPENING, "kind": rows.OPENING_QUIET_SETTLED,
                                "who": WHO})])


def _for_question(decisions: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    return [d for d in decisions if d.get("source") == "agenda"
            and d.get("origin") == pursuit.ORIGIN and d.get("store_key") == key]


def test_a_the_armed_question_with_the_highest_want_is_the_deciders_chosen_act(store):
    """He is present, awake and silent past the decider's own quiet; the armed
    question is the highest want there is. The decider's chosen act is that
    question, put to him. RED on pre-585 code: the agenda's cap cut the
    question's item in the write that added it, so the decider was offered
    only its wordless rung-2 bid (the curiosity candidate) and never its
    asking. MUTATION: count the kept-until-told items against the cap
    (589: or restore the cap at all)."""
    wall = _past_his_quiet(store)
    _findings_fill_the_agenda(store, wall)
    armed = curiosity.add(store, QUESTION, now=wall - 60.0, resolve_via="asked",
                          origin="page")
    assert armed["action"] == "added"
    assert pursuit.route_of(armed["key"], store.get("state", armed["key"])["json"]) \
        == pursuit.ROUTE_ASKED

    agenda.collect(store, now=wall, writers=(pursuit,))

    acted = [d for d in _quiet_settled(_task(store, wall), 7) if d.get("act")]
    assert acted, "the decider chose nothing"
    #: Every act of the occasion is that question: its own wordless bid
    #: (the curiosity candidate, keyed by the row) and its asking.
    assert all(d.get("store_key") == armed["key"] or d.get("candidate_why") == armed["key"]
               for d in acted), acted
    spoken = [d for d in acted if d["rung"] in rows.WINDOW_SPOKEN_RUNGS]
    assert spoken, ("the question was never put to him: the only act was "
                    f"{[(d['source'], d['rung']) for d in acted]}")
    assert _for_question(spoken, armed["key"]) == spoken[:1], spoken


def _night_asked(store) -> tuple[str, float]:
    """A page's gap armed on the lookup route, the lookup tried, then re-armed
    on the next night on the route to him (the page's own pass, 545/568)."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-b")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", ["Allison is his partner"]),
               ("She works at a clinic", ["Allison works at the clinic"])],
        #: BRIEF 742: the look reads her told lines into `knows` (the form is
        #: `tell_ask`) and `new` falls by the overlap of the gap's content
        #: words with them. "what she does there" has one content word,
        #: "allison", that every told line holds: new 0.5, its price halved
        #: below the remark's rung on an unanswered question. This gap's
        #: answer is in no row; its words are mostly new (new 0.875).
        missing=["the trail she hikes on weekends"], gist="Allison: his partner",
        summary="She is his partner.")))
    (key,) = [k for k, r in curiosity.open_rows(store) if r.get("origin") == "page"]
    curiosity.progress(store, key, "searched; nothing sourced came back", now=at + 5.0)
    H.night(store, at, H.NoCalls())
    (ask,) = pages.load_page(store, "allison")["asks"].values()
    assert ask["key"] == key and ask["route"] == pursuit.ROUTE_ASKED, ask
    return key, at


def test_b_a_question_rearmed_on_consecutive_nights_keeps_the_pressure_it_had_built(store):
    """The question put to him is re-armed by the page's next pass. Its row
    keeps the want it had built (the re-arm reinforces, it never writes it
    back down to a fresh arm), and the decider, offered it after each night,
    prices it at no less than before. RED on pre-585 code: with the agenda's
    cap full of findings the question was never on the agenda after either
    night, so the decider had nothing of it to price. MUTATION: count the
    kept-until-told items against the cap (589: or restore the cap at all)."""
    key, at = _night_asked(store)
    wall = _past_his_quiet(store)
    _findings_fill_the_agenda(store, wall)

    agenda.collect(store, now=wall, writers=(pursuit,))
    first = _for_question(_quiet_settled(_task(store, wall), 11), key)
    salience_before = curiosity.effective_salience(store.get("state", key)["json"], wall)

    out = H.night(store, at + DAY, H.NoCalls())
    assert out["questions"]["rearmed"] == 1, out["questions"]
    later = _past_his_quiet(store)
    row = store.get("state", key)["json"]
    assert curiosity.is_open(row) and pursuit.route_of(key, row) == pursuit.ROUTE_ASKED
    assert curiosity.effective_salience(row, later) >= salience_before, (
        "the re-arm wrote the question's want back down")

    agenda.collect(store, now=later, writers=(pursuit,))
    second = _for_question(_quiet_settled(_task(store, later), 12), key)

    assert first, "night one: the decider was never offered the question"
    assert second, "night two: the decider was never offered the question"
    assert float(second[0]["want"]) >= float(first[0]["want"]) > 0.0, (first, second)


def test_no_count_bounds_the_items_that_can_age_out(store):
    """BRIEF 589 (was `test_the_cap_still_bounds_the_items_that_can_age_out`):
    the cap is gone. Beside the findings, twenty-seven items that can age out
    all stand; they leave by their shelves, not by a count."""
    wall = seeded_now(store)
    _findings_fill_the_agenda(store, wall)
    state = agenda.load(store, now=wall)
    for i in range(27):
        agenda.add(state, agenda.Item(subject=f"thought {i}", origin="becoming"),
                   now=wall + 1.0 + i)
    others = [r for r in state["items"] if not agenda.kept_until_told(r)]
    assert {r["subject"] for r in others} == {f"thought {i}" for i in range(27)}
    assert sum(1 for r in state["items"] if agenda.kept_until_told(r)) == FINDINGS
