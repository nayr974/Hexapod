"""BRIEF 499: what the robot found reaches him, and any two interests on one
subject merge.

`personality.md` section 3.4 (the agenda, the one decider) and 4.2
(interests). Step 0, read off gx10-1's store from 2026-11-16T01:33:33Z: four
findings each became ONE agenda item (origin `goal`, value 6.0, best moment
`attentive_episode`) and none was ever spoken. At his arrivals nobody was yet
attending, so the opening's moment was `any` and no finding was due; at the
attentive openings the gate priced each at 6.0 against rung 4's 8.0 and
refused it `cost` (or `no_drive` under the his-turn and post-unmute dampers).

THE WIRING UNDER TEST: `goals.finding_item` (the one pricer: a finding for a
goal grown from his turn carries his want, `FINDING_HIS_VALUE`, and suits any
opening) through `record_lookup`'s offer and `goals.agenda_items`' re-offer of
an untold finding whose item is live; `perform` -> `_tell_finding` ->
`goals.told` (the finding marked told, `goals.told` row) and the item
dropped; `interests.same_subject` -> `merge_duplicates` on every `save`.

DOUBLES ONLY: a real `Store` under tmp_path (never the live one), the gate on
a real moment (484's), 138's submit-engine double. Every instant derives from
a ledger row this file seeds (no date literal). Every arm was SEEN TO FAIL on
the pre-499 tree (origin/main 26003bad).
"""

from __future__ import annotations

import asyncio

import pytest
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.social import rows
from brain.store import Store
from mind.common import iso

from mind import agenda, goals, interests, residents
from tests.rules.test_492_a_goal_step_is_carried_out import (
    MTG,
    SOURCE,
    _ledger,
    seeded_wall,
)
from tests.rules.test_social_perform import _SubmitEngine

SESSION = "reachy"
FOUND = "Matte sleeves hold static because the plastic is an insulator; a dry wipe clears it."
SAID = "I looked it up: matte sleeves hold static, a dry wipe clears it -- one page said so."
HIS_TURN_ID = 26030
VG = "Verify if VG refers to the same person on two dates"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-499.db") as handle:
        yield handle


def _goal(store, at: float, *, title: str = MTG, his: bool = True) -> dict:
    """One goal; `his` cites a turn of his (`from`, as `_take_new` stores it)."""
    state = goals.load(store)
    goal = goals.mint(state, title=title, now=at,
                      next_step="Look up why matte sleeves attract dust online, "
                                "before he next sleeves cards.")
    assert goal is not None
    if his:
        goal[goals.FROM_FIELD] = [{"kind": goals.CITE_TURN, "ref": HIS_TURN_ID}]
        goal["cites"] = [f"t{HIS_TURN_ID}"]
    else:
        goal[goals.FROM_FIELD] = [{"kind": goals.CITE_INTEREST, "ref": "VG"}]
        goal["cites"] = ["i1"]
    goals.save(store, state, now=at)
    return goal


def _found(store, at: float, goal: dict) -> dict:
    """The lookup's result recorded on the goal; returns its agenda row."""
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-499", "found": [
        {"kind": "DETAIL", "key": "k", "text": FOUND, "source": SOURCE}]}, now=at)
    assert out["advanced"] and out["agenda"], out
    (row,) = _finding_rows(store, at)
    return row


def _finding_rows(store, at: float) -> list[dict]:
    return [r for r in agenda.load(store, now=at)["items"]
            if str(r.get("store_key") or "").startswith(goals.FINDING_KEY_PREFIX)]


def _gate(store, wall0: float):
    """The real gate on a real moment (484's); the wall clock moves with `now[0]`."""
    now = [wall0]
    m = moment_mod.Moment(store, relay=None, rest=None, clock=lambda: now[0],
                          wall=lambda: now[0])
    g = moment_mod.Gate(store, m, clock=lambda: now[0], wall=lambda: now[0], rng=None)
    return g, now


#: His arrival: he is in the room and not yet attending -- the scene every
#: live arrival opening carried in step 0 (4 agenda items drained, not 13).
ARRIVAL = {"people": [{"who": "id:Ryan", "attentive": False}]}


def _at_arrival(store, wall: float) -> tuple[list[dict], list]:
    """What the one raiser drains at his arrival (`_agenda_candidates`' reads)."""
    state = agenda.load(store, now=wall)
    due = agenda.due(state, now=wall, moment=moment_mod._opening_kind(ARRIVAL),
                     present=["id:Ryan"])
    found = [r for r in due if str(r.get("store_key") or "").startswith(
        goals.FINDING_KEY_PREFIX)]
    return found, [agenda.to_candidate(r, now=wall) for r in found]


# ----------------------------------- (1) it clears the floor at his arrival


def test_a_finding_for_his_goal_clears_the_floor_at_his_arrival_with_no_other_pressure(store):
    """A goal grown from his turn; its finding is offered at his arrival (no
    one attending yet) and the gate acts on it at rung 4 with no pressure, no
    damper and no help from welcome. RED on pre-499 code: the item asked for
    an attentive episode, so nothing was due at his arrival, and at 6.0 it
    could not clear rung 4's 8.0 anyway."""
    wall = seeded_wall(store)
    _found(store, wall, _goal(store, wall))

    found, candidates = _at_arrival(store, wall + 60.0)

    assert len(found) == 1, "nothing offers the finding at his arrival"
    (candidate,) = candidates
    gate, _now = _gate(store, wall + 60.0)
    decision = gate.decide(candidate, episode="e-499-arrival", present=["id:Ryan"])
    assert decision["pressure"] == 0.0 and decision["dampers"] == 0.0, decision
    assert decision["rung"] == rows.RUNG_WORDS, decision
    assert decision["act"] is True and decision["why"] == "act", decision
    assert decision["act_p"] > decision["floor"], decision


def test_a_finding_for_the_robots_own_goal_keeps_the_goals_price(store):
    """A goal the robot grew from an interest, not from his turn: its finding
    is offered at his arrival too, at the goal's own 6.0. It was outweighed by
    rung 4's 8.0; since 696 a remark costs 5.0 and the goal's own price clears
    it -- the gate's ordinary arithmetic, with the cost Ryan ruled."""
    wall = seeded_wall(store)
    _found(store, wall, _goal(store, wall, title=VG, his=False))

    found, candidates = _at_arrival(store, wall + 60.0)

    assert len(found) == 1 and found[0]["value"] == agenda.VALUE_BY_ORIGIN[goals.ORIGIN]
    gate, _now = _gate(store, wall + 60.0)
    decision = gate.decide(candidates[0], episode="e-499-own", present=["id:Ryan"])
    assert decision["value"] == pytest.approx(agenda.VALUE_BY_ORIGIN[goals.ORIGIN])
    assert decision["floor"] == pytest.approx(moment_mod.RUNG_COST[rows.RUNG_WORDS])
    assert decision["act"] is True and decision["why"] == "act", decision


def test_an_item_offered_before_499_is_repriced_at_the_next_collect(store):
    """The four live items were written at 6.0 and `attentive_episode`. The
    goals writer re-offers an untold finding whose item is still on the agenda
    at its price now: the same item (same id, same `created_ts`, so its shelf
    is not stretched), at his want and any opening. RED on pre-499 code: the
    writer offered only the focus goal."""
    wall = seeded_wall(store)
    goal = _goal(store, wall)
    row = _found(store, wall, goal)
    state = agenda.load(store, now=wall)
    for item in state["items"]:
        if item["id"] == row["id"]:
            item["value"], item["best_moment"] = 6.0, agenda.MOMENT_ATTENTIVE
    agenda.save(store, state)

    agenda.collect(store, now=wall + 600.0, writers=(goals,))

    (after,) = _finding_rows(store, wall + 600.0)
    assert after["id"] == row["id"] and after["created_ts"] == row["created_ts"], after
    assert after["value"] == goals.FINDING_HIS_VALUE > 8.0, after
    assert after["best_moment"] == agenda.MOMENT_ANY, after


# ---------------------------------------- (2) told once, and marked told


def _decision(store, wall: float) -> dict:
    """The gate's own act on the finding, joined as `MomentTask._decide` joins it."""
    (row,), (candidate,) = _at_arrival(store, wall)
    gate, _now = _gate(store, wall)
    decision = gate.decide(candidate, episode="e-499-tell", present=["id:Ryan"])
    assert decision["act"] is True, decision
    meta = candidate.meta
    return dict(decision) | {"opening": rows.OPENING_ARRIVAL, "source": candidate.source,
                             "agenda_id": meta["agenda_id"], "subject": meta["subject"],
                             "origin": meta["origin"], "store_key": meta["store_key"],
                             "why": candidate.why}


def _tell(store, wall: float, decision: dict) -> dict:
    engine = _SubmitEngine(store, SAID)
    out = asyncio.run(perform_mod.perform(decision, store=store, engine=engine,
                                          speech_enabled=True, tts_ok=lambda: True,
                                          session_id=SESSION, opening="op499",
                                          now=wall))
    assert out["performed"] is True and len(engine.turns) == 1, out
    return out


def test_the_finding_is_spoken_once_and_marked_told(store):
    """The gate's act performed: the words job is handed the finding's own
    words with what it looked at, the finding on the goal is marked told with
    what was said, one `goals.told` row names it, and its item leaves the
    agenda. RED on pre-499 code: nothing marked a finding told and the item
    stayed on the agenda to be raised again."""
    wall = seeded_wall(store)
    goal = _goal(store, wall)
    _found(store, wall, goal)
    decision = _decision(store, wall + 60.0)
    #: The words the act site resolves: the finding, and where it looked.
    note = residents.note_for_key(store, decision["store_key"])
    assert FOUND[:40] in note and SOURCE in note, note

    _tell(store, wall + 60.0, decision)

    live = goals.find(goals.load(store), goal["id"])
    (finding,) = live[goals.FINDINGS_FIELD]
    assert finding.get(goals.TOLD_FIELD), finding
    assert SAID[:30] in str(finding.get(goals.TOLD_SAID_FIELD)), finding
    (told,) = _ledger(store, goals.EVENT_TOLD)
    assert told["goal"] == goal["id"] and told["n"] == finding["n"], told
    assert _finding_rows(store, wall + 61.0) == [], "the told finding is still on the agenda"
    #: The raise lands on the goal's `heard`, as 441's does, with what was said.
    assert any(e["note"] == goals.RAISED_PREFIX + SAID for e in live.get("heard") or ()), live


def test_a_finding_of_a_closed_goal_is_marked_told_on_its_archived_row(store):
    """The live anti-static goal closed three seconds after its finding: the
    finding is still told, and marked on the archived row."""
    wall = seeded_wall(store)
    goal = _goal(store, wall)
    _found(store, wall, goal)
    state = goals.load(store)
    live = goals.find(state, goal["id"])
    live["status"] = "done"
    goals.archive_closed(state, now=wall + 1.0)
    goals.save(store, state, now=wall + 1.0)
    assert goals.find(goals.load(store), goal["id"]) is None

    _tell(store, wall + 60.0, _decision(store, wall + 60.0))

    (archived,) = [g for g in goals.load(store)["archived"] if g["id"] == goal["id"]]
    (finding,) = archived[goals.FINDINGS_FIELD]
    assert finding.get(goals.TOLD_FIELD), finding


def test_a_told_finding_is_not_offered_again(store):
    """Once told, no writer puts it back: the goals writer offers nothing for
    it at the next collect, and nothing is due for it at his next arrival.
    RED on pre-499 code: there was no told mark and the item stood."""
    wall = seeded_wall(store)
    goal = _goal(store, wall)
    _found(store, wall, goal)
    _tell(store, wall + 60.0, _decision(store, wall + 60.0))

    offered = [i for i in goals.agenda_items(store, now=wall + 600.0)
               if str(i.store_key or "").startswith(goals.FINDING_KEY_PREFIX)]
    agenda.collect(store, now=wall + 600.0, writers=(goals,))

    assert offered == [], offered
    assert _finding_rows(store, wall + 600.0) == []
    assert _at_arrival(store, wall + 900.0)[0] == []


# --------------------------------------------- (3) the merge is general


QX_A = 'Is the "QX" shorthand used for one person on two different days'
QX_B = "Ryan's shorthand QX identity consistency across dates"


def _seed(store, at: float, *entries: tuple[str, float]) -> None:
    state = interests.load(store)
    state["interests"] = [{"topic": t, "charge": c, "last": iso(at),
                           "evidence": [f"e:{t}"], "status": "active", "meta": False,
                           "created": iso(at)} for t, c in entries]
    interests.save(store, state, now=at)


def test_two_interests_on_one_subject_merge_whatever_their_names(store):
    """A pair no list names, saying one thing in different words (an acronym
    they both spell and a content word beside it): merged at the row's next
    write, the weaker retired into the stronger with its charge and evidence,
    no entry deleted. RED on pre-499 code: only the hand-named VG pair merged."""
    wall = seeded_wall(store)
    _seed(store, wall, (QX_A, 0.3), (QX_B, 0.15))

    state = interests.load(store)
    every = interests.entries(state, status=None)
    assert [e["topic"] for e in every] == [QX_A, QX_B], "an entry was deleted"
    strong, weak = every
    assert strong["status"] == interests.ACTIVE and not strong.get(interests.MERGED_INTO_FIELD)
    assert weak.get(interests.MERGED_INTO_FIELD) == QX_A, weak
    assert strong["charge"] > 0.3 and f"e:{QX_B}" in strong["evidence"], strong
    (row,) = _ledger(store, interests.MERGED_EVENT)
    #: BRIEF 504: the record carries the words the one matcher joined them on.
    assert [{k: m[k] for k in ("merged", "into")} for m in row["merged"]] == [
        {"merged": QX_B, "into": QX_A}], row
    assert row["merged"][0]["on"] == ["qx", "shorthand"], row


def test_the_merge_names_no_pair():
    """The rule is the content words alone: no hand-named pair is left."""
    assert not hasattr(interests, "KNOWN_SAME")
    assert interests.same_subject(
        'Is Ryan\'s "VG" abbreviation used for the same person on 2026-10-31 and 2026-11-1',
        "Ryan's abbreviation VG identity consistency across two dates")
    #: One shared acronym alone is not one subject.
    assert not interests.same_subject("MTG deck building", "MTG tournament prices")
    assert not interests.same_subject("Thai Food", "Dragon Shield Sleeves")
