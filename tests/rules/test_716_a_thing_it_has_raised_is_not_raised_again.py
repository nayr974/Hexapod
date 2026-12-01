"""Brief 716: a thing it has raised is not raised again.

11-30 22:24Z and 12-01 01:09Z, the live session: the robot raised its head
wobble twice (turns 47719, 47769); his challenges and his assent to the
confession were read as answers. This file holds the one-shot cleanup
(`tools/subject_retire_716.py`) and the forward rules.
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest
from brain.store import Store

from mind import agenda, curiosity
from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _tool():
    path = ROOT / "tools" / "subject_retire_716.py"
    spec = importlib.util.spec_from_file_location("subject_retire_716", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed(store, mod) -> None:
    """The live rows as they stood at 01:30Z 12-01, by their own fields."""
    for key in mod.NOT_HIS:
        store.set("state", key, {"json": {"question": "Did the head wobble ...?",
                                          "status": "open", "kind": "question"}},
                  writer="test")
    for key in mod.RECLOSE:
        store.set("state", key, {"json": {
            "question": "Do your head wobbles bother you?", "status": "resolved",
            "answer": "There's absolutely nothing in the log about that.",
            "resolve_via": "asked", "resolved_source": "turn:47724",
            "resolved_why": "he answered it in turn 47724"}}, writer="test")
    (told,) = list(mod.TOLD)
    store.set("state", told, {"json": {
        "question": "Something I said to you on Friday about my head -- did you "
                    "actually say it, or did I invent it?",
        "status": "resolved", "answer": "That is true.", "resolve_via": "asked",
        "resolved_source": "turn:47770", "resolved_why": "he answered it in turn 47770"}},
        writer="test")
    wobble = "curiosity.did-the-head-wobble-he-called-an-earthq-ee8b407f"
    ref, _ = agenda.offer(store, agenda.Item(
        subject=wobble, origin="curiosity", target="id:Ryan", best_moment="any",
        why="curiosity", store_key=wobble, family=wobble), now=1796088000.0)
    assert ref


def test_the_716_cleanup_dry_runs_then_closes_by_the_routes(store):
    mod = _tool()
    _seed(store, mod)
    wobble = "curiosity.did-the-head-wobble-he-called-an-earthq-ee8b407f"
    plan = mod.plan(store)
    assert [r["would_act"] for r in plan] == [True] * 6
    by = {r["key"]: r for r in plan}
    assert by[wobble]["agenda_items"], "the live item is shown before"
    assert by[wobble]["before"]["status"] == "open"
    # the dry run wrote nothing
    assert curiosity.is_open(store.get("state", wobble)["json"])

    done = mod.apply(store, now=1796090000.0)
    assert all(d["done"] for d in done)
    for key in (*mod.NOT_HIS, *mod.RECLOSE):
        row = store.get("state", key)["json"]
        assert curiosity.declined_by_him(row), key
        assert not curiosity.answered_by_him(row), key
        assert row["answer"] == ""
    for key in mod.RECLOSE:
        assert store.get("state", key)["json"]["answer_was"].startswith("There's")
    (told,) = list(mod.TOLD)
    row = store.get("state", told)["json"]
    assert row["status"] == "resolved" and row["answer"] == ""
    assert row["answer_was"] == "That is true."
    assert row["told"] == {"line_turn": 47769, "reply_turn": 47770}
    assert not curiosity.answered_by_him(row), "told, not answered"
    assert {d["key"]: d["agenda_items_left"] for d in done}[wobble] == []
    events = [r["json"].get("event") for r in store.query("ledger", where={"source": "memory"})]
    assert events.count(mod.EVENT) == 1
    # idempotent
    assert not any(r["would_act"] for r in mod.plan(store))


# ===================================================================== part 2
#
# THE ROWS (gx10-1, read-only, bench/716): 11-30 22:24:07Z turn 47719 (a
# `connect` item, 9eca7efc, met `curiosity.i-asked-you-that-one-straight-...`),
# his 47720 "When did you ask that?", 47722 "Show me the line.", 47724
# "There's absolutely nothing in the log about that."; 12-01 01:09:42Z turn
# 47769 (a `curiosity` item, e53917fb, `...-6bd61f12`), his 47770 "That is
# true.". DOUBLES ONLY: a real `Store` on tmp_path, the real gate on a real
# moment (500's), a fake embedder. Every instant derives from a row seeded here.

import time  # noqa: E402

from brain.social import moment as moment_mod  # noqa: E402
from brain.social import perform, rows  # noqa: E402
from mind.candidates import Candidate, ref_for  # noqa: E402
from mind.common import epoch  # noqa: E402

from mind import attention, cooling, recount, residents, subject, worth  # noqa: E402

SESSION = "reachy"
L47719 = ("I asked you straight whether the head wobbles bother you or you like them, and you "
          "gave me the name of the thing instead of an answer. [EMOTION:thinking] I think "
          "that's the better answer of the two. [EMOTION:happy]")
L47721 = "Just now, a few minutes ago. [EMOTION:thinking] You'd just come back from the clinic."
L47723 = ("You mean the head wobble? I don't have a written line — I asked it out loud a "
          "few minutes ago, whether they bother you or you like them.")
L47725 = ("You're right. I checked, and the name Jon Funk isn't anywhere in what you've said "
          "— it traces back to a note I made on the 26th with nothing behind it.")
L47769 = ("On another subject. [EMOTION:thinking] I said a thing a while back about my head "
          "wobbling, whether you mind it or like it. Turns out I made the whole thing up. "
          "There was no question, and you never answered one.")
FRIDAY = "curiosity.something-i-said-to-you-on-friday-about-6bd61f12"
FRIDAY_Q = ("Something I said to you on Friday about my head — did you actually say it, "
            "or did I invent it?")
FRIDAY_FOUND = ("It was not Friday and it was two separate statements rather than one: the "
                "wobble-as-earthquake line and the antennas-off line, both from today, eight "
                "turns apart. What I invented was the day, and the mystery that went with it.")
#: 01:09:38Z less 22:24:07Z, the live rows' own gap.
GAP_S = 9931.2


def _turn(store, role: str, text: str, *, source: str | None = None,
          outcome: str | None = None) -> tuple[int, float]:
    row = {"session_id": SESSION, "role": role, "text": text}
    if source:
        row["source"] = source
    ident = int(store.append("turns", row, writer="test.716"))
    if outcome:
        store.set_speech_outcome(ident, outcome=outcome, writer="test.716")
    got = store.query("turns", where={"id": ident}, limit=1)[0]
    return ident, float(epoch(got["ts"]))


def _the_first_raise_and_his_challenges(store) -> float:
    """Turns 47719-47725 as the live session holds them."""
    _id, at = _turn(store, "assistant", L47719, outcome="spoken")
    _turn(store, "user", "When did you ask that?", source="voice")
    _turn(store, "assistant", L47721, outcome="cut")
    _turn(store, "user", "Show me the line.", source="voice")
    _turn(store, "assistant", L47723, outcome="spoken")
    _turn(store, "user", "There's absolutely nothing in the log about that.", source="voice")
    _turn(store, "assistant", L47725, outcome="spoken")
    return at


def _friday(store, *, status: str = "open") -> None:
    store.set("state", FRIDAY, {"json": {
        "question": FRIDAY_Q, "status": status, "kind": "question", "why": "inner_life idea",
        "work": [{"kind": "detail", "text": FRIDAY_FOUND, "ts": 1.0}],
        "details": [{"text": FRIDAY_FOUND, "source": "turn 47268, turn 47307", "ts": 1.0}]}},
        writer="test.716")


def _gate(store, wall0: float):
    now = [wall0]
    m = moment_mod.Moment(store, relay=None, rest=None, clock=lambda: now[0],
                          wall=lambda: now[0])
    g = moment_mod.Gate(store, m, clock=lambda: now[0], wall=lambda: now[0], rng=None)
    return g, now


def _friday_offer(value: float = 12.6) -> Candidate:
    """The 01:09:38Z chosen row's offer: origin curiosity, value 12.6, rung 4."""
    return Candidate(source="agenda", target=None, value=value, lowest_rung=rows.RUNG_WORDS,
                     why="curiosity",
                     meta={"agenda_id": "curiosity:id:Ryan:curiosity something i said to "
                                        "you on friday abou",
                           "subject": "curiosity something i said to you on friday abou",
                           "origin": "curiosity", "store_key": FRIDAY})


# -------------------------------------------- (a) the first line's weight holds the second


def test_the_second_head_wobble_line_is_refused_on_the_firsts_weight(store):
    """RED before 716: his "When did you ask that?" was his take-up of 47719,
    so its 12.0 halved every 30 min and weighed 0.26 at 01:09:38Z (the live
    row's `subject` 3.60, 0.26 of it 47719's); the offer acted. Now a
    challenge is no take-up: 47719 keeps the ignored half-life (7.4 at
    165 min) and the offer is held on it, the row naming the line."""
    at = _the_first_raise_and_his_challenges(store)
    _friday(store)
    gate, _now = _gate(store, at + GAP_S)
    decision = gate.decide(_friday_offer(), episode="e-716-a", present=[])
    assert decision["act"] is False, decision
    assert decision["held_by"] == subject.SUBJECT_BAR, decision
    assert decision["subject_pressure"] > 7.0, decision
    assert decision["said_lately"].startswith("said 165 min ago: "), decision
    assert "head wobble" in decision["said_lately"], decision
    assert moment_mod.choice_of(_friday_offer(), decision)["said_lately"] == \
        decision["said_lately"]


def test_his_answer_is_still_a_take_up(store):
    """The control: a real reply still takes the line up (30-min half-life)."""
    _id, at = _turn(store, "assistant", L47719, outcome="spoken")
    _turn(store, "user", "They don't bother me, I like them.", source="voice")
    lines = subject.lines_of(subject.read_turns(store, now=at + 60, session=SESSION))
    assert lines[0]["answered_at"] is not None


def test_a_challenge_is_no_take_up_and_clears_nothing(store):
    _id, at = _turn(store, "assistant", L47719, outcome="spoken")
    _turn(store, "user", "When did you ask that?", source="voice")
    _turn(store, "user", "You already said that about the head wobbles.", source="voice")
    lines = subject.lines_of(subject.read_turns(store, now=at + 60, session=SESSION))
    assert lines[0]["answered_at"] is None
    assert lines[0]["later"][lines[0]["later_from"]:] == []


# --------------------------------- (a) a different record near in meaning carries it


class _Embedder:
    """A fake embedder: texts mentioning the guitar point one way, the rest
    another (707's gateway call shape)."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts, **_kw):
        self.calls.append(list(texts))
        return [[1.0, 0.05] if ("guitar" in t.lower() or "six" in t.lower())
                else [0.0, 1.0] for t in texts]


GUITAR_LINE = "Do you actually play that guitar on the wall, or is it just there to look at?"
NEAR_ITEM = "the six-string instrument hanging above the desk"
FAR_ITEM = "the tropical houseplant he is giving up on, two meters tall"


def _item(store, subject_text: str, *, now: float) -> str:
    state = agenda.load(store, now=now)
    item = agenda.Item(subject=subject_text, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic")
    agenda.add(state, item, now=now)
    assert agenda.save(store, state)
    return item.ident()


def _offer(ident: str, text: str) -> Candidate:
    return Candidate(source="agenda", target=None, value=9.0, lowest_rung=rows.RUNG_WORDS,
                     why="topic", meta={"agenda_id": ident, "subject": text, "origin": "topic"})


def test_a_different_record_near_in_meaning_to_a_line_just_spoken_carries_its_weight(store):
    """RED before 716: the words matcher shares no two words between the line
    and the item (guitar / six-string instrument), so the item paid nothing.
    The meaning tick embeds both off the voice path and the gate weighs it;
    an unrelated item is untouched."""
    import asyncio

    from brain.mind_loop import said_meaning

    _id, at = _turn(store, "assistant", GUITAR_LINE, outcome="spoken")
    near = _item(store, NEAR_ITEM, now=at)
    far = _item(store, FAR_ITEM, now=at)
    assert not subject.match(GUITAR_LINE, NEAR_ITEM)
    out = asyncio.run(said_meaning.tick(store, _Embedder(), now=at + 30.0))
    assert out["error"] is None and out["items"] == 1, out
    gate, now = _gate(store, at + 60.0)
    gate.ahead_of_tick()
    held = gate.decide(_offer(near, NEAR_ITEM), episode="e-716-b", present=[])
    other = gate.decide(_offer(far, FAR_ITEM), episode="e-716-b", present=[])
    assert held["subject_pressure"] > 11.0, held
    assert held["said_lately"].startswith("said 1 min ago: Do you actually play"), held
    assert other["subject_pressure"] == 0.0 and other["said_lately"] == "", other
    assert ref_for(near) in (store.get("state", subject.MEANING_STATE)["json"]
                             [subject.MEANING_ITEMS_KEY])


def test_the_bar_is_the_labelled_samples():
    assert subject.MEANING_BAR == 0.78


# --------------------------------------- (b) his rebuke closes it and cools its neighbours


ATE = "curiosity.i-asked-you-that-one-straight-and-you-g-4756bfac"
NEIGHBOUR = "curiosity.did-the-head-wobble-he-called-an-earthq-ee8b407f"
NEIGHBOUR_Q = ("Did the head wobble he called an earthquake get worse or better once he was "
               "up and moving, or did he not notice at all?")


def _row(store, key: str) -> dict:
    return store.get("state", key)["json"]


def _ledger(store, event: str, source: str = "social") -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": source})
            if r["json"].get("event") == event]


def _seed_rebuke(store) -> tuple[str, str, float]:
    """The 22:24Z raise: a connect that met `...-4756bfac`, a neighbour on
    the head wobble, an unrelated item."""
    raised = time.time() - 30.0
    store.set("state", ATE, {"json": {"question": "I asked you that one straight ...",
                                      "status": "open", "kind": "question"}}, writer="t")
    store.set("state", NEIGHBOUR, {"json": {"question": NEIGHBOUR_Q, "status": "open",
                                            "kind": "question"}}, writer="t")
    connect = attention.connect_item("the C is his to tell me", strength=1.0,
                                     event_row=8006277, met_row="q42a5",
                                     name="I asked you that one straight", family=ATE)
    neighbour = agenda.Item(subject=NEIGHBOUR, origin="curiosity", best_moment="any",
                            why="curiosity", store_key=NEIGHBOUR, family=NEIGHBOUR)
    far = agenda.Item(subject=FAR_ITEM, origin="topic", best_moment="any", why="topic")
    state = agenda.load(store, now=raised)
    for item in (connect, neighbour, far):
        agenda.add(state, item, now=raised)
    assert agenda.save(store, state)
    assert perform._mark_raised(store, {"agenda_id": connect.ident(), "origin": "connect"},
                                at=raised, session_id=SESSION)
    _turn(store, "assistant", L47719, outcome="spoken")
    return connect.ident(), far.ident(), raised


def test_his_rebuke_closes_the_raised_item_and_cools_its_neighbours(store):
    """RED before 716: "When did you ask that?" read as his answer -- the
    cooling cleared (8006830), the connect named no curiosity, the neighbour
    stayed whole. Now: the met curiosity is closed as not his, its family
    cools, the head-wobble neighbour's family and key cool by the family
    weights, the unrelated item is untouched, and the Wanting page's row
    carries his words."""
    connect, far, raised = _seed_rebuke(store)
    _turn(store, "user", "When did you ask that?", source="voice")
    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    assert curiosity.declined_by_him(_row(store, ATE))
    assert _ledger(store, cooling.EVENT_NOT_HIS)
    state = agenda.load(store)
    assert agenda.family_row(state, ATE)["state"] == agenda.FAMILY_COOLING
    assert agenda.family_row(state, NEIGHBOUR)["state"] == agenda.FAMILY_COOLING
    mine = next(r for r in state["items"] if r.get("store_key") == NEIGHBOUR)
    assert agenda.cooling_factor(state, mine, now=raised + cooling.WINDOW_S + 2.0) < 1.0
    other = next(r for r in state["items"] if r.get("id") == far)
    assert agenda.cooling_factor(state, other, now=raised + cooling.WINDOW_S + 2.0) == 1.0
    assert not agenda.family_row(state, str(other.get("family") or "")).get("state") \
        == agenda.FAMILY_COOLING
    assert [r["via"] for r in _ledger(store, agenda.EVENT_NEIGHBOUR_COOLED)] == ["words"]
    (closed,) = _ledger(store, agenda.EVENT_CLOSED_BY_HIM)
    assert closed["how"] == agenda.CLOSED_NOT_HIS
    assert closed["his_words"] == "When did you ask that?"
    assert closed["line"].startswith("I asked you straight")
    #: and the connect item stood on that record: it leaves with it
    assert not [r for r in state["items"] if r.get("id") == connect]


def test_a_rebuke_answers_no_question_and_is_no_win(store):
    """RED before 716: the answer judgement closed two questions with "There's
    absolutely nothing in the log about that." (8006669), and 711's standing
    would have counted "When did you ask that?" as an answer."""
    from brain.mind_loop import curiosity_answers as ca

    store.set("state", NEIGHBOUR, {"json": {"question": NEIGHBOUR_Q, "status": "open"}},
              writer="t")
    store.set("state", FRIDAY, {"json": {"question": FRIDAY_Q, "status": "open"}}, writer="t")
    judge = ca.AnswerJudge(store, gateway=None)
    for heard, asked, key in (("There's absolutely nothing in the log about that.", L47723,
                               NEIGHBOUR), ("That is true.", L47769, FRIDAY)):
        turn_id, _ = _turn(store, "user", heard, source="voice")
        ex = ca.Exchange(heard=heard, said="", who="", run_id="r", session_id=SESSION,
                         turn_id=turn_id, asked=asked)
        pool = [(key, _row(store, key), 1.0)]
        out = judge.apply(ex, turn_id, heard, pool, {"answered": [1], "settled": []})
        assert out["closed"] == [] and out["declined"] is True, out
        assert curiosity.is_open(_row(store, key)), key
    assert judge.counters[ca.NOT_AN_ANSWER] == 1
    for words in ("When did you ask that?", "Show me the line.",
                  "There's absolutely nothing in the log about that.",
                  "You already said that."):
        assert cooling.reading(words, L47719) == cooling.READ_REFUSED, words
    assert cooling.reading("They don't bother me.", L47719) == cooling.READ_ANSWERED
    from mind import receptivity

    assert worth.verdict_of({"event": cooling.EVENT_NOT_HIS, "declined": True}) == \
        receptivity.NEGATIVE
    assert worth.verdict_of({"event": cooling.EVENT_TOLD, "told": True}) == \
        receptivity.NEUTRAL


# ------------------------------------------------ (b) a confession heard once is told


def test_a_confession_heard_once_is_closed_as_told_and_not_offered_again(store):
    """RED before 716: "That is true." to "Turns out I made the whole thing
    up" resolved 6bd61f12 with "That is true." as his answer and took its
    family up (8016255). Now his hearing it closes it as told: no answer,
    not his, its family cooled; it is never offered again."""
    raised = time.time() - 30.0
    _friday(store)
    item = agenda.Item(subject=FRIDAY, origin="curiosity", best_moment="any",
                       why="curiosity", store_key=FRIDAY, family=FRIDAY)
    state = agenda.load(store, now=raised)
    agenda.add(state, item, now=raised)
    assert agenda.save(store, state)
    assert perform._mark_raised(store, {"agenda_id": item.ident(), "origin": "curiosity"},
                                at=raised, session_id=SESSION)
    line_id, _ = _turn(store, "assistant", L47769, outcome="spoken")
    _turn(store, "user", "That is true.", source="voice")
    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    row = _row(store, FRIDAY)
    assert curiosity.told_to_him(row) and not curiosity.answered_by_him(row)
    assert row["answer"] == "" and row[curiosity.TOLD_FIELD]["line_turn"] == line_id
    assert _ledger(store, cooling.EVENT_TOLD)
    state = agenda.load(store)
    assert agenda.family_row(state, FRIDAY)["state"] == agenda.FAMILY_COOLING
    assert not [r for r in state["items"] if r.get("store_key") == FRIDAY]
    (closed,) = _ledger(store, agenda.EVENT_CLOSED_BY_HIM)
    assert closed["how"] == agenda.CLOSED_TOLD and closed["his_words"] == "That is true."
    #: and it is covered: the same question is not minted again
    assert curiosity.answered(store, FRIDAY_Q) == FRIDAY


# ----------------------------------------------- (c) the writer 697 B did not cover


def test_its_own_error_is_not_a_question_for_him_nor_a_finding_said_to_him(store):
    """RED before 716: `pursuit.agenda_items` (origin `curiosity`) offered
    6bd61f12 with "What I invented was the day" quoted to him."""
    from mind import pursuit

    _friday(store)
    row = _row(store, FRIDAY)
    row["resolve_via"] = "asked"
    store.set("state", FRIDAY, {"json": row}, writer="t")
    assert recount.own_error(FRIDAY_Q) and recount.own_error(L47769)
    assert not recount.own_error(NEIGHBOUR_Q)
    assert not recount.own_error("Did you make that up?")
    assert FRIDAY not in [k for k, _r in pursuit.asked_rows(store, now=time.time())]
    assert "What I invented" not in residents.note_for_key(store, FRIDAY)


def test_a_connect_that_met_a_curiosity_names_it():
    item = attention.connect_item("x", strength=1.0, event_row=1, met_row="q1",
                                  name="the want", family=ATE)
    assert item.family == ATE and agenda.met_curiosity(item) == ATE


def test_a_cooled_item_with_no_topic_key_keeps_its_cooling_through_the_sweep(store):
    """RED before 716: the sweep pruned the cooling table to the rows'
    `topic_key` field, so an item with none (an asked curiosity, a connect,
    a goal) lost its cooling at the next collect. Live 12-01: 124 items, the
    table held 2 keys and none below 1.0, after 45 cools in 708's week."""
    now = time.time()
    store.set("state", NEIGHBOUR, {"json": {"question": NEIGHBOUR_Q, "status": "open"}},
              writer="t")
    item = agenda.Item(subject=NEIGHBOUR, origin="curiosity", best_moment="any",
                       why="curiosity", store_key=NEIGHBOUR, family=NEIGHBOUR)
    state = agenda.load(store, now=now)
    agenda.add(state, item, now=now)
    stored = agenda.from_row(next(r for r in state["items"] if r.get("store_key") == NEIGHBOUR))
    cooling.cool(state, agenda.key_for(stored), now=now)
    assert agenda.save(store, state)
    agenda.collect(store, now=now + 600.0)
    state = agenda.load(store)
    row = next(r for r in state["items"] if r.get("store_key") == NEIGHBOUR)
    assert agenda.cooling_factor(state, row, now=now + 601.0) < 1.0
