"""BRIEF 505: at an opening the best thing it has is said first, and a finding
does not die untold.

`personality.md` section 8 (the gate) and section 7 (the agenda, the one
decider). On 2026-11-16 from 15:40Z (gx10-1, read-only): 61 `social.initiate`
rows, refusals cost 249, resting 101, `acted_this_episode` 84, posterior 39,
no_drive 4; 8 lines spoken, none a finding, with five findings at 9.0 on the
agenda. The occasion decided its candidates in the order the drain listed
them, the first act of a (subject, rung) refused every later one outright,
and the agenda's 24-item cap let a finding go with no row.

THE WIRING UNDER TEST: `MomentTask._initiate` -> `_price` (`Gate.price`,
nothing committed) -> `best_first` -> `_decide` -> `Gate.decide` (`price` +
`_commit`) with the episode's said-pressure (`_episode_pressure`,
`EPISODE_W` x 0.5^(age/`EPISODE_HL_S`)) on the floor in place of the
`acted_this_episode` refusal; `_chosen_and_passed` -> `choice_of` ->
`initiate_row`'s `chosen` / `passed_over`; `goals.finding_item` (kept until
told, `finding_want`) through `agenda.add` / `sweep` / `due` /
`to_candidate`, and `goals.untold_finding_items`' restore at `collect`.

DOUBLES ONLY: a real `Store` under tmp_path (never the live one), the gate on
a real moment, 453's task rig with its answerer double. Every instant derives
from a row this file seeds (no date literal). Every arm was SEEN TO FAIL on
the pre-505 tree (1f51e65c).
"""

from __future__ import annotations

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.candidates import Candidate

from mind import agenda, goals, reach_out, residents
from tests.rules.test_453_the_gates_two_dead_parts import _Clocks, _room, build
from tests.rules.test_453_the_gates_two_dead_parts import seeded_wall as wall_453
from tests.rules.test_492_a_goal_step_is_carried_out import SOURCE, _ledger, seeded_wall
from tests.rules.test_499_what_it_found_reaches_him import (
    _at_arrival,
    _finding_rows,
    _found,
    _gate,
    _goal,
)
from tests.rules.test_social_initiate import latest_initiate

FINDING_KEY = "mind.goals.finding:investigate anti static#1"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-505.db") as handle:
        yield handle


def _finding(value: float = 9.0) -> Candidate:
    """A finding's offer at rung 4, as `agenda.to_candidate` builds one."""
    return Candidate(source="agenda", target=None, value=value,
                     lowest_rung=rows.RUNG_WORDS, why="goal",
                     meta={"agenda_id": "goal:-:found 1 investigate anti static",
                           "subject": "found 1 investigate anti static",
                           "origin": "goal", "store_key": FINDING_KEY})


def _remark(value: float = 8.5, why: str = "ritual") -> Candidate:
    """An arrival remark at rung 4, at a lower want than the finding."""
    return Candidate(source="agenda", target=None, value=value,
                     lowest_rung=rows.RUNG_WORDS, why=why,
                     meta={"agenda_id": f"{why}:-:welcome back", "subject": "welcome back",
                           "origin": why})


# --------------------------------------------- (1) the best thing goes first


def _opening_with(store, offered: list[Candidate]):
    wall = wall_453(store)
    clocks = _Clocks(wall)
    _m, _gate_, task = build(store, clocks)
    task._agenda_candidates = lambda scene, now: list(offered)
    _room(store, wall)
    return task


def test_the_finding_is_performed_over_a_lesser_remark_listed_first(store):
    """His arrival offers an arrival remark (8.5) and a finding (9.0), the
    remark listed first. Both clear rung 4 alone; the finding, the most want
    after its pressures, is the one performed, and the remark is held by the
    said-pressure the finding's line leaves. RED on pre-505 code: the remark
    acted first and the finding was refused `acted_this_episode`."""
    task = _opening_with(store, [_remark(), _finding()])

    out = task.tick()

    spoken = [d for d in (out or {}).get("decisions") or ()
              if d.get("rung") == rows.RUNG_WORDS]
    assert [d["store_key"] for d in spoken] == [FINDING_KEY], spoken
    row = latest_initiate(store)
    assert row["refused"] == {"cost": 1}, row
    assert row["held_by"] == {"said": 1}, row


# ------------------------------------- (2) acted_this_episode is said-pressure


def test_after_one_line_a_strong_want_is_performed_and_a_weak_one_held_by_said(store):
    """One line in the episode: a weak want (8.5) is held as `cost` with the
    episode's said-pressure named and numbered; a strong one (15.0) clears it
    and is performed. RED on pre-505 code: both were refused
    `acted_this_episode`, a rule no want could clear."""
    wall = seeded_wall(store)
    gate, _now = _gate(store, wall)
    first = gate.decide(_finding(), episode="e-505", present=[])
    assert first["act"] is True, first

    weak = gate.decide(_remark(), episode="e-505", present=[])
    strong = gate.decide(_remark(15.0, why="intention"), episode="e-505", present=[])

    assert weak["act"] is False and weak["why"] == "cost", weak
    assert weak["held_by"] == "said", weak
    assert weak["episode_said"] == pytest.approx(moment_mod.EPISODE_W), weak
    assert weak["pressures"]["episode_said"] == pytest.approx(moment_mod.EPISODE_W), weak
    assert strong["act"] is True, strong
    assert "acted_this_episode" not in rows.GATE_REFUSALS


def test_the_episode_pressure_is_477s_said_pressure_and_decays(store):
    """The term is 477's said-pressure (`W_SAID`, `SAID_HL_S`) on the gate's
    own record of the act, so it decays with the act's age and is not a
    count: half of it is left one half-life on."""
    assert moment_mod.EPISODE_W == reach_out.W_SAID
    assert moment_mod.EPISODE_HL_S == reach_out.SAID_HL_S
    wall = seeded_wall(store)
    gate, now = _gate(store, wall)
    assert gate.decide(_finding(), episode="e-505-d", present=[])["act"] is True
    now[0] = wall + moment_mod.EPISODE_HL_S

    later = gate.price(_remark(), episode="e-505-d", present=[])

    assert later["episode_said"] == pytest.approx(moment_mod.EPISODE_W / 2.0, rel=1e-3)


def test_a_wordless_burst_is_still_one_act_by_its_own_pressure(store):
    """142 Part 4's burst (several curiosities, one subject, one rung, one
    episode) is still one act: the rest are refused `cost`, held by the
    episode's pressure under its old name, not by a rule."""
    wall = seeded_wall(store)
    gate, _now = _gate(store, wall)
    whys, held = [], []
    for i in range(5):
        d = gate.decide(Candidate(source="curiosity", target=None, value=8.0,
                                  lowest_rung=rows.RUNG_COMPOSED, why=f"q{i}"),
                        episode="e-505-b", present=[])
        whys.append(d["why"])
        held.append(d["held_by"])
    assert whys == ["act"] + ["cost"] * 4, whys
    assert held[1:] == [moment_mod.EPISODE_HELD_BY] * 4, held


# --------------------------------------------- (3) no expiry untold


def test_a_finding_older_than_the_old_expiry_is_still_on_the_agenda(store):
    """A finding a day and an hour old: still on the agenda after a collect,
    still due at his arrival, its want decayed a little and not gone. RED on
    pre-505 code: `sweep` expired it at the origin's one-day shelf (a stale
    read re-added it under a fresh stamp, as on gx10-1 at 16:14Z)."""
    wall = seeded_wall(store)
    first = _found(store, wall, _goal(store, wall))
    later = wall + agenda.SHELF_LIFE_S[goals.ORIGIN] + 3600.0

    agenda.collect(store, now=later, writers=(goals,))

    (row,) = _finding_rows(store, later)
    #: Kept, not expired and re-added under a fresh stamp (the pre-505 path:
    #: `sweep` dropped it and the writer's stale read put it back).
    assert row["created_ts"] == first["created_ts"], row
    assert [r for r in _ledger(store, agenda.EVENT_EXPIRED)] == []
    assert row[agenda.UNTIL_TOLD_FIELD], row
    found, candidates = _at_arrival(store, later + 60.0)
    assert len(found) == 1 and candidates[0] is not None
    assert 8.0 < candidates[0].value < goals.FINDING_HIS_VALUE, candidates[0]


def test_the_cap_cuts_every_other_item_before_a_finding(store):
    """The agenda at its cap, the finding its oldest item: a new item cuts an
    older non-finding, never the finding. RED on pre-505 code: the oldest
    went, whatever it was, with no row."""
    wall = seeded_wall(store)
    _found(store, wall, _goal(store, wall))
    state = agenda.load(store, now=wall)
    for i in range(agenda.CAP + 3):
        agenda.add(state, agenda.Item(subject=f"thought {i}", origin="becoming"),
                   now=wall + 1.0 + i)
    assert agenda.save(store, state)

    assert len(_finding_rows(store, wall + 60.0)) == 1
    #: BRIEF 585: the finding takes no place under the cap, so the cap's
    #: `agenda.CAP` are the other items and the finding stands beside them.
    assert len(agenda.load(store, now=wall + 60.0)["items"]) == agenda.CAP + 1


def test_an_untold_finding_with_no_item_is_restored_at_collect(store):
    """A finding whose item left the agenda untold (the cap's cut) is put
    back from the stored finding at the next collect, with one
    `goals.finding_restored` row; nothing is deleted. RED on pre-505 code:
    the goals writer re-offered only a finding whose item was still live."""
    wall = seeded_wall(store)
    goal = _goal(store, wall)
    row = _found(store, wall, goal)
    state = agenda.load(store, now=wall)
    assert agenda.drop(state, row["id"]) and agenda.save(store, state)
    assert _finding_rows(store, wall + 1.0) == []

    agenda.collect(store, now=wall + 600.0, writers=(goals,))

    (back,) = _finding_rows(store, wall + 600.0)
    assert back["id"] == row["id"], back
    (restored,) = _ledger(store, goals.EVENT_FINDING_RESTORED)
    assert restored["goal"] == goal["id"] and restored["n"] == 1, restored
    #: Once back, the next collect restores nothing more.
    agenda.collect(store, now=wall + 1200.0, writers=(goals,))
    assert len(_ledger(store, goals.EVENT_FINDING_RESTORED)) == 1


def test_a_newer_finding_replaces_the_older_and_carries_it(store):
    """Two untold findings for one goal: one item, the newer's, whose words
    carry the older's; telling it marks both told. RED on pre-505 code: two
    items stood, each said on its own."""
    wall = seeded_wall(store)
    goal = _goal(store, wall)
    _found(store, wall, goal)
    second = "A grounded mat under the sleeving tray drains the charge too."
    goals.record_lookup(store, goal["id"], {"run_id": "r-505", "found": [
        {"kind": "DETAIL", "key": "k2", "text": second, "source": SOURCE}]},
        now=wall + 120.0)

    (row,) = _finding_rows(store, wall + 121.0)
    assert row["store_key"].endswith("#2"), row
    note = residents.note_for_key(store, row["store_key"])
    assert second[:30] in note and "dry wipe" in note, note

    assert goals.told(store, row["store_key"], now=wall + 200.0, said="told") is not None
    live = goals.find(goals.load(store), goal["id"])
    assert all(f.get(goals.TOLD_FIELD) for f in live[goals.FINDINGS_FIELD]), live
    assert goals.untold_finding_items(store, now=wall + 300.0) == []


# --------------------------------------------- (4) the row says why


def test_the_initiate_row_carries_the_chosen_and_the_best_passed_over(store):
    """The occasion's row names the candidate performed and the best one
    passed over, each with its want, its floor and every pressure by name
    with its number. RED on pre-505 code: the row carried counts only."""
    task = _opening_with(store, [_remark(), _finding()])
    task.tick()
    row = latest_initiate(store)

    chosen, passed = row["chosen"], row["passed_over"]
    assert set(row) == set(rows.INITIATE_KEYS)
    assert chosen["store_key"] == FINDING_KEY and chosen["why"] == "act", chosen
    assert chosen["want"] == pytest.approx(9.0) and chosen["floor"] == pytest.approx(8.0)
    assert chosen["pressures"]["rung_cost"] == pytest.approx(8.0), chosen
    assert passed["subject"] == "welcome back" and passed["why"] == "cost", passed
    assert passed["held_by"] == "said", passed
    assert passed["pressures"]["episode_said"] == pytest.approx(moment_mod.EPISODE_W)
    assert passed["floor"] == pytest.approx(sum(passed["pressures"].values())), passed
    for name in ("rung_cost", "empty_bid", "said", "episode_said", "recent_act",
                 "subject"):
        assert name in passed["pressures"], passed
