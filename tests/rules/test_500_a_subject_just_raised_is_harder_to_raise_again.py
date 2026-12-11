"""BRIEF 500: a subject it has just raised is harder to raise again.

`personality.md` section 8 (the gate) and sections 4 and 7 (goals, the
agenda). Decision 189 (Ryan, 2026-11-16: "I do find it got fixated on one
topic (magic card sleeves) and kept bringing it up multiple times"). Step 0
(`bench/500/step0.md`, gx10-1 read-only): 17 sleeve lines since
2026-11-15 00:00Z, by four doors -- arrival greetings, curiosities and topics
on the sleeves, items on OTHER things that the prompt steered onto them, and
the focus goal's sleeve question in every prompt.

THE WIRING UNDER TEST: `brain.social.moment.Gate.decide` -> `_subject_pressure`
-> `mind.subject.pressure_on` over the live session's own turns
(`subject.lines_of`), held as `subject` and counted on `social.initiate`'s
`held_by`; `perform` -> `_stamp_goal_raise` -> `goals.raised` -> `ask_mates` /
`mark_asked`, `goals.agenda_items` -> `asked_elsewhere`, and `goals.heard`
settling every goal asked together; `ContextAssembler.build` ->
`LiveBlockSource.self_block(turn=...)` -> `self_block._goal` ->
`subject.turn_on`, with the goal out of the sealed `## On my mind`.

DOUBLES ONLY: a real `Store` under tmp_path (never the live one), the gate on
a real moment (484's), `l4.words` replaced by a run that speaks. Every instant
derives from a row this file seeds (the store stamps each turn); no date
literal. Every arm was SEEN TO FAIL on the pre-500 tree (cfc2e2e2 + 8ae1dec1).
"""

from __future__ import annotations

import asyncio
import pathlib

import pytest
from brain.context import self_block as sb
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import render_on_my_mind
from brain.social import l4, rows
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.store import Store
from mind.candidates import Candidate
from mind.common import epoch, write_state

from mind import agenda, cooling, goals, subject
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
SLEEVE_LINE = "[EMOTION:happy] [LOOK:ryan] Hey. Back at the sleeves, or finally done?"
SLEEVE_OFFER = "which sleeves does he actually want instead, once the matte ones are off"
OTHER_OFFER = "the tropical houseplant he is giving up on, two meters tall"
BRAND = "Identify the matte sleeve brand he is sticking with"
BRAND_ASK = "Ask Ryan if the matte ones he is sticking with are Dragon Shield or another brand."
MTG = "Engage with the Star Trek starter set"
MTG_ASK = "Ask Ryan which brand of matte sleeves he is sticking with: Dragon Shield or another."
SAID = "Are you sticking with the Dragon Shield matte sleeves, or another brand?"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-500.db") as handle:
        yield handle


def _turn(store, role: str, text: str, *, source: str | None = None) -> float:
    """One turn of the live session; returns the instant the store stamped."""
    row = {"session_id": SESSION, "role": role, "text": text}
    if source is not None:
        row["source"] = source
    ident = store.append("turns", row, writer="test.500")
    got = store.query("turns", where={"id": ident}, limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


def _robot(store, text: str) -> float:
    return _turn(store, "assistant", text)


def _his(store, text: str) -> float:
    return _turn(store, "user", text, source="voice")


def _names_the_sleeves(store) -> None:
    """BRIEF 504: the store holds the live interest that names the sleeves
    (gx10-1, 2026-11-16: "Dragon Shield Sleeves"), so "sleeve" is a word
    distinctive for this store and joins a line and an offer by itself (the
    one matcher, `subject.match_words`). Before 504 one shared word did."""
    write_state(store, "mind.interests", {"interests": [
        {"topic": "Dragon Shield Sleeves", "status": "active", "charge": 0.2}]},
        writer="test.500")


def _gate(store, wall0: float):
    """The real gate on a real moment (484's); the wall clock moves with `now[0]`."""
    now = [wall0]
    m = moment_mod.Moment(store, relay=None, rest=None, clock=lambda: now[0],
                          wall=lambda: now[0])
    g = moment_mod.Gate(store, m, clock=lambda: now[0], wall=lambda: now[0], rng=None)
    return g, now


def _offer(text: str, value: float = 9.0, *, why: str = "topic") -> Candidate:
    """An agenda offer at rung 4 whose subject is `text` (a curiosity's slug)."""
    return Candidate(source="agenda", target=None, value=value,
                     lowest_rung=rows.RUNG_WORDS, why=why,
                     meta={"agenda_id": f"topic:-:{text[:40]}", "subject": text,
                           "origin": "topic"})


# ------------------------------------------- (1) pressure by subject, at the gate


def test_a_second_offer_on_a_subject_just_raised_is_held_and_another_subject_is_spoken(store):
    """A sleeve line was just said and ignored. An offer on the sleeves is
    held as `cost` with `held_by` "subject" and the shared word named; an
    offer on another subject, at the same value, is performed. RED on
    pre-500 code: no term reads what was said by subject, so both acted."""
    _names_the_sleeves(store)
    said_at = _robot(store, SLEEVE_LINE)
    gate, _now = _gate(store, said_at + 60.0)

    held = gate.decide(_offer(SLEEVE_OFFER), episode="e-500-a", present=[])
    other = gate.decide(_offer(OTHER_OFFER, why="topic-other"), episode="e-500-a",
                        present=[])

    assert held["act"] is False and held["why"] == "cost", held
    assert held["held_by"] == moment_mod.SUBJECT_HELD_BY == subject.SUBJECT_BAR, held
    assert held["subject_pressure"] > 0.0 and "sleev" in held["subject_words"], held
    assert other["act"] is True, other
    assert other["subject_pressure"] == 0.0 and other["subject_words"] == [], other


def test_the_subject_term_is_counted_on_the_occasion_row():
    """`social.initiate` names the term that held each refusal."""
    row = moment_mod.initiate_row(ts="t", occasion="o", opening=None, who=None,
                                  skipped_answered=0, drained={}, decided=2,
                                  refused={"cost": 1}, held=0,
                                  held_by={subject.SUBJECT_BAR: 1})
    assert row["held_by"] == {"subject": 1}, row


def test_his_raising_the_subject_himself_clears_it(store):
    """The robot's sleeve line, his reply (not on the sleeves: his take-up),
    another line of its own, then HIM on the sleeves: the sleeve offer pays
    nothing and is performed. RED on pre-500 code at the term's absence
    (no `subject_pressure` on the decision)."""
    _robot(store, SLEEVE_LINE)
    _his(store, "Went out for dinner.")
    _robot(store, "Fair. Dinner first was the right call.")
    his_at = _his(store, "Sleeving, more sleeving, endless sleeving.")
    #: Past his turn's own damper (`HIS_TURN_FADE_S`), which is not this term.
    gate, _now = _gate(store, his_at + moment_mod.HIS_TURN_FADE_S + 60.0)

    decided = gate.decide(_offer(SLEEVE_OFFER), episode="e-500-c", present=[])

    assert decided["subject_pressure"] == 0.0, decided
    assert decided["act"] is True, decided


def test_an_ignored_subject_stays_down_longer_than_one_he_took_up(tmp_path):
    """Two conversations, one line on the sleeves each: ignored in one, taken
    up (his next turn) in the other. Two hours on, the ignored subject still
    holds the offer and the taken-up one lets it through. RED on pre-500
    code: neither carried any pressure."""
    decided = {}
    for name in ("ignored", "taken_up"):
        with Store.open(tmp_path / f"{name}.db") as handle:
            _names_the_sleeves(handle)
            at = _robot(handle, SLEEVE_LINE)
            if name == "taken_up":
                at = _his(handle, "Halfway, maybe a hundred and fifty.")
            gate, _now = _gate(handle, at + 7200.0)
            decided[name] = gate.decide(_offer(SLEEVE_OFFER), episode=f"e-500-{name}",
                                        present=[])

    ignored, taken = decided["ignored"], decided["taken_up"]
    assert ignored["subject_pressure"] > taken["subject_pressure"] > 0.0, decided
    assert ignored["act"] is False and ignored["held_by"] == "subject", ignored
    assert taken["act"] is True, taken


# ------------------------------------------- (2) one subject, one voice


@pytest.fixture()
def spoken(monkeypatch):
    """`l4.words` replaced by a run that SPEAKS the sleeve question."""
    calls: list[dict] = []

    async def words(engine, store, **kw):
        calls.append(kw)
        await asyncio.sleep(0)
        return {"admitted": True, "reason": "", "text": SAID,
                "run_id": f"run-500-{len(calls)}"}

    monkeypatch.setattr(l4, "words", words)
    return calls


def _two_goals(store, at: float) -> tuple[dict, dict]:
    state = goals.load(store)
    brand = goals.mint(state, title=BRAND, now=at - 60.0, next_step=BRAND_ASK)
    mtg = goals.mint(state, title=MTG, now=at - 30.0, next_step=MTG_ASK)
    assert brand is not None and mtg is not None
    assert goals.asks_him(brand["next_step"]) and goals.asks_him(mtg["next_step"])
    state["focus_id"] = brand["id"]
    goals.save(store, state, now=at)
    write_state(store, "mind.mood", {"valence": 0.3, "valence_baseline": 0.1},
                writer="test.500")
    return brand, mtg


def _raise_in_words(store, goal: dict, *, at: float) -> None:
    """The focus goal raised IN WORDS through perform's words path."""
    item = agenda.Item(subject=str(goal["id"]), origin=goals.ORIGIN, target=None,
                       best_moment=goals.BEST_MOMENT, why="goal",
                       topic_key=cooling.topic_key(str(goal["title"])))
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    decision = {"act": True, "rung": rows.RUNG_WORDS, "agenda_id": item.ident(),
                "origin": goals.ORIGIN, "subject": str(goal["id"]), "why": "goal"}
    out = asyncio.run(perform_mod.perform(decision, store=store, speech_enabled=True,
                                          now=at))
    assert out["performed"] is True, out


def test_a_question_asked_for_one_goal_is_not_asked_for_another(store, spoken):
    """Two goals hold the sleeve-brand question. Raised for one, it is marked
    asked on the other (`asked_by`, the raise on its list), and when the other
    becomes the focus its question is not offered again. RED on pre-500
    code: the second goal knew nothing and offered the same question."""
    at = _robot(store, "Hello.")
    brand, mtg = _two_goals(store, at)
    _raise_in_words(store, brand, at=at)

    state = goals.load(store)
    state["focus_id"] = mtg["id"]
    goals.save(store, state, now=at + 1.0)

    offered = [i for i in goals.agenda_items(store, now=at + 60.0)
               if i.subject == mtg["id"]]
    assert offered == [], "the second goal asked its own copy of the question"
    other = goals.find(goals.load(store), mtg["id"])
    assert other[goals.ASKED_BY_FIELD] == brand["id"], other
    assert any(str(e.get("note") or "").startswith(goals.RAISED_PREFIX)
               for e in other.get("heard") or ()), other


def test_his_answer_settles_the_question_for_both_goals(store, spoken):
    """His answer, heard on the goal that asked, is heard on the other too:
    both hold it as an answer no step has used. RED on pre-500 code: only
    the goal that asked heard it."""
    at = _robot(store, "Hello.")
    brand, mtg = _two_goals(store, at)
    _raise_in_words(store, brand, at=at)
    his_at = _his(store, "Sticking with the matte ones, Dragon Shield.")
    turn = store.query("turns", order="id desc", limit=1)[0]["id"]

    assert goals.heard(store, brand["id"], "Sticking with the matte ones, Dragon Shield.",
                       turn=turn, at=his_at) is not None

    state = goals.load(store)
    for ident in (brand["id"], mtg["id"]):
        answer = goals.unused_answer(goals.find(state, ident))
        assert answer is not None and answer.get("turn") == turn, ident


# ------------------------------------------- (3) the goal in a reply


def _focus_goal_rows(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=BRAND, now=at - 60.0, next_step=BRAND_ASK)
    assert goal is not None
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=at)
    return goal


def stub_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _self_of(store, text: str, *, at: float) -> str:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, live=LiveBlockSource(store))
    built = asm.build(text, now=at)
    return "\n".join(str(m.get("content") or "") for m in built.messages)


def test_the_goal_reaches_a_reply_only_when_his_turn_is_on_its_subject(store):
    """The focus goal is the sleeve brand. His turn on the sleeves gets the
    goal's line; his turn about his forehead does not, nor does an arrival.
    RED on pre-500 code: every turn's Self block carried it."""
    at = _robot(store, "Hello.")
    _focus_goal_rows(store, at)

    line = "Working toward: " + BRAND
    assert line in _self_of(store, "Still on the matte sleeves.", at=at)
    assert line not in _self_of(store, "I had my hand on my forehead.", at=at)
    assert line not in _self_of(store, "[camera-presence] Ryan just arrived.", at=at)


def test_the_sealed_on_my_mind_no_longer_carries_the_goal(store):
    """The sealed section reaches every turn, so the goal is not in it. RED
    on pre-500 code: `## On my mind` carried `Working toward: ...`."""
    at = _robot(store, "Hello.")
    _focus_goal_rows(store, at)
    payload = {goals.STANDING_STATE: goals.load_standing(store), "curiosities": {}}

    assert "Working toward" not in render_on_my_mind(payload, now=at)


def test_an_inner_pass_and_a_turnless_caller_keep_the_goal_line(store):
    """The robot's own work on its goals is not a reply: an inner-life pass
    keeps the line, and so does a caller that names no turn."""
    at = _robot(store, "Hello.")
    _focus_goal_rows(store, at)
    #: BRIEF 943 (d): the Self block reads the goals' standing row.
    rows_ = {goals.STANDING_STATE: goals.load_standing(store),
             sb.TURN_TEXT_KEY: "about my forehead"}
    inner = sb.compose(rows_, now=at, inner=True)
    plain = sb.compose({goals.STANDING_STATE: goals.load_standing(store)}, now=at)
    assert any(ln.startswith("Working toward:") for ln in inner), inner
    assert any(ln.startswith("Working toward:") for ln in plain), plain


# ------------------------------------------- (4) a told finding weighs on the next


def test_a_told_finding_stamps_the_raise_and_weighs_on_the_next_finding(tmp_path):
    """Planning's ruling on 499's choice (decision 189): telling a finding is
    the robot bringing its goal up. The tell stamps `last_proactive_at`, and
    the next finding on the same subject is weighed by all three terms --
    `said` (the spoken initiative), `goal_raised` (the stamp) and `subject`
    (the told line is an assistant turn on the sleeves) -- and held. RED on
    the 499 tree: `goals.told` left `last_proactive_at` unstamped, so the
    next finding carried no `goal_raised` bar."""
    from tests.rules.test_492_a_goal_step_is_carried_out import SOURCE, seeded_wall
    from tests.rules.test_499_what_it_found_reaches_him import (
        _decision,
        _found,
        _tell,
    )
    from tests.rules.test_499_what_it_found_reaches_him import _goal as _goal_499

    with Store.open(tmp_path / "told.db") as store:
        wall = seeded_wall(store)
        goal = _goal_499(store, wall)
        _found(store, wall, goal)
        _tell(store, wall + 60.0, _decision(store, wall + 60.0))

        state = goals.load(store)
        assert epoch(state.get("last_proactive_at")) == pytest.approx(wall + 60.0, abs=1.0), \
            state.get("last_proactive_at")

        later = wall + 60.0 + moment_mod.HIS_TURN_FADE_S + 60.0
        out = goals.record_lookup(store, goal["id"], {"run_id": "r-500", "found": [
            {"kind": "DETAIL", "key": "k2", "text": "Anti-static matte sleeves exist; "
             "a dry wipe of each card before sleeving keeps the dust off.",
             "source": SOURCE}]}, now=later)
        assert out["agenda"], out
        rows_ = [r for r in agenda.load(store, now=later)["items"]
                 if str(r.get("store_key") or "").startswith(goals.FINDING_KEY_PREFIX)]
        (row,) = rows_
        candidate = agenda.to_candidate(row, now=later)
        gate, _now = _gate(store, later)
        decided = gate.decide(candidate, episode="e-500-told", present=["id:Ryan"])

    assert decided["said"] > 0.0, decided
    assert decided["bar_by"] == goals.RAISED_BAR and decided["bar"] > 0.0, decided
    assert decided["subject_pressure"] > 0.0 and "sleev" in decided["subject_words"], decided
    assert decided["act"] is False and decided["why"] == "cost", decided
