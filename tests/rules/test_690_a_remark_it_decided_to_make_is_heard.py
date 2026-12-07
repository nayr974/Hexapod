"""BRIEF 690: a remark it decided to make is heard.

Over 14 days to 2026-11-29T05:46Z, 39 of the 104 rung-4 `social.act` rows on
gx10-1 were undelivered: 24 refused by l4's own words pressure in bursts (one
tick deciding the same want at several openings while the first words call
ran), 5 refused at submit, 4 INSTEAD, 2 STAY_SILENT, 2 preempted, 1 engine
error, 1 directive echo. `await_terminal` returns `""` for SILENT, ABORTED,
ERROR and a timeout alike, and l4 called every empty reply `stay_silent`.

What is pinned here, each item first seen red on 87ffc893b:

(1) l4 reads the run's STATE and NAMES each outcome, on its row, the act row
    and the console's Speaking up;
(2) nothing heard (not by the model's choice) charges neither l4's words
    pressure nor the gate's episode pressure, keeps no intention fired and
    spends no ritual; STAY_SILENT and INSTEAD are charged as before;
(3) an error, a timeout or a preemption keeps the want (not marked raised)
    and it waits for the next opening;
(4) the gate does not re-decide a spoken rung for the same want while its
    words call is in flight (a state, not a timer);
(5) every rung-4 line passes 660's checks (second person, no narration of its
    deliberation or of checking, the thinking filter, bearing on its item) or
    is asked for ONCE more with the reason, then dropped unspoken;
(6) the directive echo (refused twice) is one of those reasons.

The red-first fixtures for (5) are 632's ten lulls (`bench/632/lulls.jsonl`):
the five lines the bench read as failing and the four it read as said.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import random
from typing import Any

import pytest
from brain.social import l4
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store
from mind.candidates import Candidate

from tests.rules import test_315_intentions_written_where_read as t315
from tests.rules import test_316_a_ritual_is_claimed_and_honoured as t316

SESSION = "reachy"
REPO = pathlib.Path(__file__).resolve().parents[2]
LULLS = REPO / "bench" / "632" / "lulls.jsonl"
#: 632's table: #1, #2, #4, #7 and #9 failed (turn ids); #5, #6, #8 and #10
#: said it was a change of subject.
FAILED_TURNS = (43956, 43954, 43947, 43899, 43871)
SAID_TURNS = (43943, 43915, 43891, 43869)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def lulls() -> dict[int, dict[str, Any]]:
    return {int(row["turn_id"]): row for row in map(json.loads, LULLS.read_text().splitlines())}


def ctx_of(row: dict[str, Any]) -> dict[str, str]:
    """The checks' inputs for one lull, from the bench row's own decision and
    the `chosen` candidate's why (632's harness recorded both)."""
    decision = row["decision"]
    return {"subject": str(decision.get("subject") or ""), "note": "",
            "why": str((row.get("chosen") or {}).get("candidate_why") or ""),
            "cause": "", "who": "id:Ryan"}


class _Engine:
    """The engine's `submit`, writing the `runs` (and `turns`, and a directive
    refusal's) rows the real engine writes, one scripted run per submit, so
    `deliver.await_terminal` reads what it would really read."""

    def __init__(self, store: Any, script: list[tuple[str, str]], *,
                 echo: bool = False) -> None:
        self.store, self.script, self.echo = store, list(script), echo
        self.turns: list[Any] = []

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        self.turns.append(turn)
        state, said = self.script.pop(0)
        run_id = f"r690-{len(self.turns)}"
        for one in ("PENDING", state):
            self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                       "state": one}, writer="brain.turn.engine")
        if said:
            self.store.append("turns", {"session_id": SESSION, "turn_seq": len(self.turns),
                                        "role": "assistant", "text": said,
                                        "run_id": run_id}, writer="brain.turn.engine")
        if self.echo:
            from brain.turn import directive_echo

            for attempt, retried in ((1, True), (2, False)):
                self.store.append("ledger", {"source": directive_echo.SOURCE, "json": {
                    "event": directive_echo.EVENT, "run_id": run_id, "attempt": attempt,
                    "retried": retried}}, writer="brain.turn.engine")
        return run_id, Admission.RUN_NOW


def words(store: Any, engine: Any, **over: Any) -> dict[str, Any]:
    kwargs = dict(enabled=True, rest_factor=1.0, asleep=False, hold=None,
                  tts_ok=lambda: True, session_id=SESSION, who="id:Ryan", why="act",
                  subject="found 1 find a stable ichiko aoba track", origin="goal",
                  item_why="you looked something up for find a stable Ichiko Aoba track",
                  now=1_791_000_000.0)
    kwargs.update(over)
    import inspect

    #: The item's why is 690's keyword; a tree without it is driven without it,
    #: so each arm is red on what it pins and not on a TypeError.
    if "item_why" not in inspect.signature(l4.words).parameters:
        kwargs.pop("item_why")
    return asyncio.run(l4.words(engine, store, **kwargs))


def l4_rows(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": social_rows.SOURCE},
                                           order="id")
            if r["json"].get("event") == social_rows.L4]


GOOD = "Changing the subject, I found a stable Ichiko Aoba track worth holding onto."


# -------------------------------------------------- (1) every outcome NAMED


@pytest.mark.parametrize("state,said,outcome", [
    ("FINAL", GOOD, "spoken"),
    ("SILENT", "", "silent"),
    ("FINAL", "STAY_SILENT", "silent"),
    ("FINAL", "INSTEAD: 1", "instead"),
    ("ABORTED", "", "aborted"),
    ("ERROR", "", "error"),
    ("STREAMING", "", "error"),
])
def test_1_the_run_STATE_is_read_and_each_outcome_NAMED(store, state, said, outcome):
    """An ABORTED, an ERROR and a timeout came back as `stay_silent` before 690:
    `await_terminal` returns `""` for each and l4 never read `outcome.state`."""
    if state == "STREAMING":
        #: The timeout: no terminal row by the deadline.
        l4_timeout = l4.WORDS_TIMEOUT_S
        l4.WORDS_TIMEOUT_S = 0.3
    try:
        out = words(store, _Engine(store, [(state, said)]))
    finally:
        if state == "STREAMING":
            l4.WORDS_TIMEOUT_S = l4_timeout
    row = l4_rows(store)[-1]
    assert out["outcome"] == outcome == row["outcome"], (out, row)
    assert set(row) == social_rows.L4_ROW_KEYS


def test_1_a_refusal_before_the_call_is_named_refused_and_charges_nothing(store):
    class _Busy:
        async def submit(self, turn):
            from brain.turn.states import Admission

            return None, Admission.BUSY

    out = words(store, _Busy())
    assert out["outcome"] == "refused" and out["admitted"] is False, out
    assert l4_rows(store)[-1]["charged"] is False


def test_1_the_ACT_ROW_and_the_CONSOLE_carry_the_outcome(store):
    """The act row keeps one key set (`ACT_KEYS`) on both writers, and Speaking
    up says what became of the words instead of "it reached no body"."""
    from brain.console import social_views

    at = t315.epoch(t315.SAID_ON, hour=14)
    row = t315.seed_intention(store, at=at)
    engine = _Engine(store, [("ABORTED", "")])
    result = asyncio.run(perform_mod.perform(
        t315.decision_for(row), store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION, now=at))
    act = result["act"]
    assert act["outcome"] == "aborted" and act["unspeakable"] is None, act
    assert set(act) == social_rows.ACT_KEYS
    standing, sentence = social_views.decision_sentence(social_rows.ACT, act)
    assert "cut off" in sentence and "reached no body" not in sentence, sentence
    from brain.social.bid import act_row

    wordless = act_row(ts="2026-11-29T00:00:00.000Z", kind="glance", rung=0, who=None,
                       why="q", opening=None, delivered=True, clients=1, openness="",
                       f=None)
    assert wordless["outcome"] is None and set(wordless) == social_rows.ACT_KEYS


# --------------------------------------- (2) nothing heard charges nothing


def test_2_an_UNHEARD_call_does_not_weigh_on_the_next_and_a_SILENT_one_does(store):
    """l4's words pressure was charged by every admitted row, so a preempted
    or failed call held the next want for a half-life."""
    now = 1_791_000_000.0
    words(store, _Engine(store, [("ABORTED", "")]), now=now)
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=now + 1.0) == 0.0
    words(store, _Engine(store, [("ERROR", "")]), now=now + 2.0)
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=now + 3.0) == 0.0
    words(store, _Engine(store, [("SILENT", "")]), now=now + 4.0)
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=now + 5.0) > 1.9
    #: and the cap's count is a fact: three calls were made.
    assert l4.used_this_hour(store, social_rows.L4_WORDS, now=now + 5.0) == 3


def test_2_a_PREEMPTED_intention_is_put_back_and_a_SILENT_one_stays_fired(store):
    at = t315.epoch(t315.SAID_ON, hour=14)
    row = t315.seed_intention(store, at=at)
    asyncio.run(perform_mod.perform(
        t315.decision_for(row), store=store, engine=_Engine(store, [("ABORTED", "")]),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        now=at))
    after = t315.one_row(store)
    assert after["status"] == "open" and after["fired_count"] == 0, after
    assert t315.collect(store, now=at + 1.0), "the item left the agenda on a preempt"
    #: STAY_SILENT is the model's own choice: charged as before 690 (315's arm).
    asyncio.run(perform_mod.perform(
        t315.decision_for(row), store=store, engine=_Engine(store, [("SILENT", "")]),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        now=at + 10.0))
    assert t315.one_row(store)["status"] == "fired"


def test_2_an_ERRORED_ritual_beat_is_REVERTED_not_spent(store):
    seeded = t316.seed_beats(store)
    key = t316.roster_key(label="Ryan")
    t316.person_row(store, key, label="Ryan")
    at = t316.in_window(seeded)
    item = t316.ritual_item(store, seeded, now=at)
    asyncio.run(perform_mod.perform(
        t316.decision_for(item), store=store, engine=_Engine(store, [("ERROR", "")]),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        present=[key], now=at))
    after = t316.beat(store)
    assert after["skip_recent"] == 0 and after["last_fired"] is None, after
    assert t316.events(store)[-1] == "reverted", t316.ritual_rows(store)
    assert t316.on_agenda(store, item), "the beat's item left the agenda on an error"


BASE_WALL = 1_791_000_000.0


def gate(store: Any) -> moment_mod.Gate:
    clock = [1000.0]

    def mono() -> float:
        return clock[0]

    def wall() -> float:
        return BASE_WALL + clock[0] - 1000.0

    from tests.conftest import rest_scalar_at

    m = moment_mod.Moment(store, rest=rest_scalar_at(0.0), clock=mono, wall=wall)
    g = moment_mod.Gate(store, m, clock=mono, wall=wall, rng=random.Random(7))
    #: As the `MomentTask` that performs its decisions sets it.
    g.track_words = True
    return g


def remark(why: str = "red box") -> Candidate:
    return Candidate(source="curiosity", target=None, value=40.0,
                     lowest_rung=social_rows.RUNG_WORDS, why=why)


def test_2_the_gates_EPISODE_charge_is_taken_back_when_nothing_was_heard(store):
    """`moment.Gate._commit` stamps the act at decision time; a spoken act
    weighs on every later spoken rung of its episode."""
    g = gate(store)
    first = g.decide(remark("a"), episode="o1", present=[])
    assert first["act"] is True, first
    before = g.price(remark("b"), episode="o1", present=[])["episode_said"]
    assert before > 0.0
    assert g.words_done(first, heard=False) is True
    assert g.price(remark("b"), episode="o1", present=[])["episode_said"] == 0.0
    #: and a heard one keeps its charge.
    second = g.decide(remark("b"), episode="o1", present=[])
    assert g.words_done(second, heard=True) is False
    assert g.price(remark("c"), episode="o1", present=[])["episode_said"] > 0.0


# ------------------------------------ (3) the want is kept for the next opening


def test_3_a_preempted_want_waits_for_the_NEXT_OPENING_not_this_one(store):
    g = gate(store)
    first = g.decide(remark(), episode="o1", present=[])
    g.words_done(first, heard=False)
    again = g.decide(remark(), episode="o1", present=[])
    assert again["act"] is False and again["why"] == "kept_for_next_opening", again
    later = g.decide(remark(), episode="o2", present=[])
    assert later["act"] is True, later


def test_3_an_errored_remark_is_NOT_MARKED_RAISED(store):
    """`_mark_raised` is gated on `spoke`; pinned for each unheard state."""
    from mind import agenda

    at = t315.epoch(t315.SAID_ON, hour=14)
    row = t315.seed_intention(store, at=at)
    for state in ("ERROR", "ABORTED"):
        asyncio.run(perform_mod.perform(
            t315.decision_for(row), store=store, engine=_Engine(store, [(state, "")]),
            speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True,
            session_id=SESSION, now=at))
    state = agenda.load(store, now=at + 1.0)
    assert not (state.get("raised") or {}), state.get("raised")


# ---------------------------------------- (4) not re-decided while in flight


def test_4_the_SAME_WANT_is_not_re_decided_while_its_words_call_is_in_flight(store):
    """Live 11-26 23:04:24: one tick, several openings, the same curiosity
    decided at rung 4 at three of them; the later ones were refused by l4's
    pressure after the first was said. A STATE check: refused until its
    perform returns, whatever the clock says."""
    g = gate(store)
    first = g.decide(remark(), episode="o1", present=[])
    assert first["act"] is True
    for episode in ("o2", "o3"):
        dup = g.decide(remark(), episode=episode, present=[])
        assert dup["act"] is False and dup["why"] == "words_in_flight", dup
    other = g.decide(remark("existence"), episode="o2", present=[])
    assert other["act"] is True, "another want is not held by this one's call"
    g.words_done(first, heard=True)
    assert g.decide(remark(), episode="o4", present=[])["act"] is True


def test_4_the_moment_task_settles_the_want_when_its_perform_returns(store):
    """`MomentTask._perform` tells the gate, on every exit."""
    g = gate(store)
    decision = g.decide(remark(), episode="o1", present=[])
    task = moment_mod.MomentTask.__new__(moment_mod.MomentTask)
    task._gate = g
    task._words_settled(decision, {"performed": False, "heard": False})
    assert g._words_pending == {} and g._words_kept, (g._words_pending, g._words_kept)


def test_4_the_task_marks_its_gate_as_the_one_it_performs_for(store):
    """A gate asked alone keeps nothing in flight; the task's gate does."""
    from tests.rules import test_social_initiate as si

    m = moment_mod.Moment(store, rest=si._Rest(0.0))
    g = moment_mod.Gate(store, m, rng=None)
    assert g.track_words is False
    moment_mod.MomentTask(store, m, answerer=si._Answerer(), gate=g)
    assert g.track_words is True


# ----------------------------------------------------- (5) speakable words


#: BRIEF 769: #1 (43871, "The Spire's got you ...") failed only the item check,
#: which judged language and is the line's verdict's `off_item` now.
@pytest.mark.parametrize("turn_id", FAILED_TURNS[:4])
def test_5_632s_FAILING_topic_turn_lines_are_unspeakable(turn_id):
    row = lulls()[turn_id]
    assert l4.unspeakable(row["words"], **ctx_of(row)), row["words"]


@pytest.mark.parametrize("turn_id", SAID_TURNS)
def test_5_632s_SAID_lines_pass(turn_id):
    row = lulls()[turn_id]
    assert l4.unspeakable(row["words"], **ctx_of(row)) == "", row["words"]


def test_5_each_check_by_name():
    item = {"subject": "found 1 find a stable ichiko aoba track", "who": "id:Ryan"}
    #: BRIEF 769: the third person and the item are the verdict's.
    assert l4.unspeakable("He's busy -- I found a stable Ichiko Aoba track.",
                          **item) == ""
    assert l4.unspeakable("Let me take a look at the Ichiko Aoba track I found.",
                          **item) == "narration"
    assert l4.unspeakable("Ryan says hi, so I should respond with the track.",
                          **item) == "thinking"
    assert l4.unspeakable("The Spire's got you tonight.", **item) == ""
    assert l4.unspeakable("[EMOTION:thinking]", **item) == "tag_alone"
    assert l4.unspeakable("I found a stable Ichiko Aoba track for you.", **item) == ""


def test_5_the_REMARK_HOLD_withholds_a_line_its_check_refuses():
    """The hold is what keeps it from the speaker: `l4.check_run`, keyed by the
    run the engine sets on the hold, noted by `words` at the submit."""
    from brain.turn.gates import RemarkHold

    row = lulls()[43947]
    l4._note_context("r690-hold", ctx_of(row))
    hold = RemarkHold(speak=l4.speakable, check=l4.check_run)
    hold.run_id = "r690-hold"
    hold.feed(row["words"])
    assert hold.flush() == ("", False)
    assert hold.take_withheld() == row["words"]
    assert l4._forget_run("r690-hold") == "narration"
    good = RemarkHold(speak=l4.speakable, check=l4.check_run)
    good.run_id = "r690-unnoted"
    good.feed(GOOD)
    assert good.flush() == (GOOD, False)


def test_5_a_failing_line_is_asked_for_ONCE_MORE_with_the_reason_and_said(store):
    bad = lulls()[43947]["words"]
    engine = _Engine(store, [("SILENT", bad), ("FINAL", GOOD)])
    out = words(store, engine)
    assert len(engine.turns) == 2
    assert l4.RETRY_WORDS["narration"] in engine.turns[1].system_context
    assert out["outcome"] == "spoken" and out["text"] == GOOD, out
    row = l4_rows(store)[-1]
    assert row["retried"] is True and row["charged"] is True, row


def test_5_failing_twice_it_is_DROPPED_unspoken_and_charges_nothing(store):
    bad = lulls()[43956]["words"]
    engine = _Engine(store, [("SILENT", bad), ("SILENT", bad)])
    out = words(store, engine, now=1_791_000_000.0)
    assert len(engine.turns) == 2, "asked for once more, and only once"
    assert out["outcome"] == "dropped_unspeakable" and out["unspeakable"], out
    assert out["reason"] != "", "a dropped line must never read as spoken"
    row = l4_rows(store)[-1]
    assert row["charged"] is False and row["retried"] is True, row
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=1_791_000_001.0) == 0.0


def test_5_a_dropped_ritual_line_marks_nothing_raised_and_spends_nothing(store):
    seeded = t316.seed_beats(store)
    key = t316.roster_key(label="Ryan")
    t316.person_row(store, key, label="Ryan")
    at = t316.in_window(seeded)
    item = t316.ritual_item(store, seeded, now=at)
    bad = "Let me check whether he is up yet."
    result = asyncio.run(perform_mod.perform(
        t316.decision_for(item), store=store,
        engine=_Engine(store, [("SILENT", bad), ("SILENT", bad)]),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        present=[key], now=at))
    assert result["performed"] is False and result["outcome"] == "dropped_unspeakable"
    assert result["act"]["unspeakable"] in l4.UNSPEAKABLE, result["act"]
    after = t316.beat(store)
    assert after["skip_recent"] == 0 and after["last_fired"] is None, after
    assert t316.on_agenda(store, item)


# -------------------------------------------------------- (6) the echo


def test_6_the_DIRECTIVE_ECHO_is_dropped_unspoken_and_charges_nothing(store):
    """`speech.refused_directive` twice (the engine's one retry refused again),
    then SILENT: before 690 that read `stay_silent` and charged."""
    out = words(store, _Engine(store, [("SILENT", "")], echo=True))
    assert out["outcome"] == "echo" and out["unspeakable"] == "directive_echo", out
    assert l4_rows(store)[-1]["charged"] is False


# ----------------- planning's ruling: a ritual's greeting and the item check


class _HoldEngine(_Engine):
    """`_Engine`, with the remark hold production builds (`app.py`'s
    `RemarkHold(speak=l4.speakable, check=l4.check_run)`) judging each reply
    at its terminal, AFTER the submit returned (when `words` has noted the
    run): a line the hold withholds ends SILENT with its text on the row."""

    async def submit(self, turn: Any):
        from brain.turn.gates import RemarkHold
        from brain.turn.states import Admission

        self.turns.append(turn)
        _state, said = self.script.pop(0)
        run_id = f"r690h-{len(self.turns)}"
        self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                   "state": "PENDING"}, writer="brain.turn.engine")

        def terminal() -> None:
            hold = RemarkHold(speak=l4.speakable, check=l4.check_run)
            hold.run_id = run_id
            hold.feed(said)
            spoken, _declined = hold.flush()
            text = spoken or hold.take_withheld()
            self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                       "state": "FINAL" if spoken else "SILENT"},
                              writer="brain.turn.engine")
            self.store.append("turns", {"session_id": SESSION, "turn_seq": len(self.turns),
                                        "role": "assistant", "text": text,
                                        "run_id": run_id}, writer="brain.turn.engine")

        asyncio.get_running_loop().call_soon(terminal)
        return run_id, Admission.RUN_NOW


def raise_ritual(store: Any, lines: list[str]) -> tuple[dict[str, Any], _HoldEngine]:
    seeded = t316.seed_beats(store)
    key = t316.roster_key(label="Ryan")
    t316.person_row(store, key, label="Ryan")
    at = t316.in_window(seeded)
    item = t316.ritual_item(store, seeded, now=at)
    engine = _HoldEngine(store, [("", line) for line in lines])
    result = asyncio.run(perform_mod.perform(
        t316.decision_for(item), store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION, present=[key], now=at))
    return result, engine


@pytest.mark.parametrize("line", ["Morning.", "Good to see you up."])
def test_ruling_a_RITUALS_greeting_is_spoken_and_not_re_asked(store, line):
    """The morning-greeting ritual's "Morning." bears on nothing but the
    moment: exempt from the item check, and only from it."""
    result, engine = raise_ritual(store, [line, line])
    assert len(engine.turns) == 1, "a ritual's greeting was asked for again"
    assert result["outcome"] == "spoken" and result["performed"] is True, result


def test_ruling_a_RITUAL_line_in_the_third_person_is_the_verdicts(store):
    """BRIEF 769: the third person is the line's verdict's (`not_to_him`), not
    code's; an engine with no client makes no verdict and the line is said."""
    bad = "He's up early. Good to see him."
    result, engine = raise_ritual(store, [bad, "Morning."])
    assert len(engine.turns) == 1
    assert result["outcome"] == "spoken", result


@pytest.mark.parametrize("origin,subject", [
    ("topic", "the green lamp on the desk"),
    #: The briefing's one-line offer is not exempt.
    ("night", "While you were out I took up Dried egg. The briefing has 3 stories."),
])
def test_ruling_Morning_handed_another_item_is_the_verdicts(store, origin, subject):
    """BRIEF 769: off the item is the line's verdict's (`off_item`), not the
    word overlap's; with no client no verdict is made and the line is said."""
    engine = _HoldEngine(store, [("", "Morning."), ("", "Morning.")])
    out = words(store, engine, origin=origin, subject=subject, item_why="")
    assert len(engine.turns) == 1
    assert out["outcome"] == "spoken", out


def test_ruling_the_exemption_is_the_item_check_ONLY():
    """BRIEF 769: code keeps narration and tags; the item and the third person
    are the verdict's, whose `off_item` a greeting is exempt from
    (`hold_verdict`), and from nothing else."""
    for line, reason in (("He's up early.", ""),
                         ("Let me check whether you're up.", "narration"),
                         ("[EMOTION:happy]", "tag_alone")):
        assert l4.unspeakable(line, subject="morning greeting", greeting=True) == reason
    off = [{"kind": "off_item", "quote": "Good to see you up", "refers_to": ""}]
    assert l4.hold_verdict("Good to see you up.", off, greeting=True)[0] == []
    assert l4.hold_verdict("Good to see you up.", off)[0] == off
    him = [{"kind": "not_to_him", "quote": "He's", "refers_to": "Ryan"}]
    assert l4.hold_verdict("He's up early.", him, greeting=True)[0] == him
