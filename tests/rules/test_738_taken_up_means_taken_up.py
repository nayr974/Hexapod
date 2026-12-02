"""BRIEF 738 (4): taken up means taken up.

The 737 audit ("The taken-up flag is wrong"): `social.own_line.taken_up`
fired for 13 lines he denied and 9 he never answered: 22 of the week's 53
flags. Its cases, verbatim from the store: 47719 -> 47720 "When did you ask
that?"; 48139 -> 48140 "I don't have a white phone, I only have a black
phone." (725/726's premise denial, judged after the reply); 48972, a line
with no reply at all, flagged by his next turn on another day (50220).

Now his first turn after the line is read for what it was: past the reply
window it is no reply; a refusal, a challenge or a judged premise denial is a
denial -- its own outcome, which counts against the line's kind as a
brush-off does when no curiosity names the line; only what is left is the
take-up (and only the take-up stamps `reach_out`'s answer).

DOUBLES ONLY: a real `Store`; every instant derives from a row seeded here.
"""

from __future__ import annotations

import pytest
from brain.social import own_line
from brain.store import Store
from mind.common import epoch, read_state

from mind import cooling, reach_out, worth

SESSION = "reachy"
REF = "49f39a5cea7d2bab"
LINE = "Did you bring the white phone back to the desk after your call?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "own-line-738.db") as handle:
        yield handle


def _his(store, text, run):
    store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                           "source": "voice", "run_id": run}, writer="brain.turn")
    row = store.query("turns", order="id desc", limit=1)[0]
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "Okay.",
                           "run_id": run}, writer="brain.turn")
    return int(row["id"]), epoch(row["ts"])


def _line(store, *, at, said=LINE, curiosity=""):
    """The line spoken unprompted at `at` (no run: bounded by the clock), its
    reach-out pressure spent under its agenda ref."""
    reach_out.spend(store, now=at, ref=REF, caller="topic")
    return own_line.record(store, at=at, said=said, session_id=SESSION, origin="topic",
                           agenda_ref=REF, **({"curiosity": curiosity} if curiosity else {}))


def _events(store, event):
    return [r["json"] for r in store.query("ledger", where={"source": "social"})
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


def _answered(store):
    row = (store.get("state", reach_out.STATE) or {}).get("json") or {}
    lines = row.get("lines") or []
    return [line for line in lines if line.get("answered_at") is not None]


def _losses(store):
    kinds = (read_state(store, worth.STATE) or {}).get(worth.KINDS_KEY) or {}
    return sum(float(v.get("losses") or 0) for v in kinds.values())


def _turn_at(store):
    """The wall of a turn appended now, to put the line just before it."""
    store.append("turns", {"session_id": "bench-738", "role": "user", "text": "x"},
                 writer="test")
    return epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])


def test_his_challenge_is_a_denial_not_a_take_up_and_counts_against_the_kind(store):
    """47719 -> 47720: "When did you ask that?" -- no line names a curiosity."""
    _line(store, at=_turn_at(store) - 20.0, said="I asked you straight whether the head "
          "wobbles bother you, and you never said.")
    _his(store, "When did you ask that?", "r-47720")
    assert own_line.take_up_run(store, "r-47720", session_id=SESSION) is False
    assert _events(store, own_line.EVENT_TAKEN_UP) == []
    (denied,) = _events(store, own_line.EVENT_DENIED)
    assert denied["counted_against_kind"] is True
    assert _losses(store) == 1.0
    assert _answered(store) == [], "a denied line is not answered"
    assert own_line.read(store)["outcome"] == own_line.OUTCOME_DENIED


def test_a_denied_line_a_curiosity_names_is_counted_by_its_own_check_not_twice(store):
    _line(store, at=_turn_at(store) - 20.0,
          curiosity="curiosity.about-talking-phone-where-the-white-phone-he-pic")
    _his(store, "I don't know what you're talking about.", "r-48140")
    assert own_line.take_up_run(store, "r-48140", session_id=SESSION) is False
    (denied,) = _events(store, own_line.EVENT_DENIED)
    assert denied["counted_against_kind"] is False and _losses(store) == 0.0


def test_no_reply_inside_the_window_is_no_take_up(store):
    """48972: no reply; his next turn, much later, flagged it. The window is
    the one a raise's reply is read in (`cooling.WINDOW_S`)."""
    _line(store, at=_turn_at(store) - cooling.WINDOW_S - 60.0)
    _his(store, "Yeah.", "r-50220")
    assert own_line.take_up_run(store, "r-50220", session_id=SESSION) is False
    assert _events(store, own_line.EVENT_TAKEN_UP) == []
    assert [e["turn"] for e in _events(store, own_line.EVENT_UNANSWERED)]
    assert _answered(store) == [] and _losses(store) == 0.0


def test_a_premise_denial_judged_after_the_take_up_withdraws_it(store):
    """48139 -> 48140: the words carry no refusal phrase; the judgement finds
    the premise denied after the reply's take-up was stamped."""
    _line(store, at=_turn_at(store) - 20.0)
    turn, _at = _his(store, "I don't have a white phone, I only have a black phone.",
                     "r-48140")
    assert own_line.take_up_run(store, "r-48140", session_id=SESSION) is True
    assert len(_answered(store)) == 1
    assert own_line.denied_by_judgement(store, turn, now=_at + 5.0) is True
    row = own_line.read(store)
    assert row["taken_up_at"] is None and row["outcome"] == own_line.OUTCOME_DENIED
    assert _answered(store) == [], "its reach-out answer is withdrawn"
    (denied,) = _events(store, own_line.EVENT_DENIED)
    assert denied["by"] == "judgement" and denied["withdrew_take_up"] is True


def test_a_premise_denial_judged_before_the_take_up_read_is_a_denial(store):
    _line(store, at=_turn_at(store) - 20.0)
    turn, _at = _his(store, "I don't have a white phone, I only have a black phone.",
                     "r-48140")
    assert own_line.denied_by_judgement(store, turn, now=_at + 1.0) is True
    assert own_line.take_up_run(store, "r-48140", session_id=SESSION) is False
    assert _events(store, own_line.EVENT_TAKEN_UP) == []
    assert own_line.read(store)["outcome"] == own_line.OUTCOME_DENIED


def test_his_answer_inside_the_window_is_still_the_take_up(store):
    """48923 -> 48924 "Only on film." (the Caine chain): a take-up."""
    _line(store, at=_turn_at(store) - 20.0,
          said="Did you ever see Michael Caine on stage, or just on film?")
    _his(store, "Only on film.", "r-48924")
    assert own_line.take_up_run(store, "r-48924", session_id=SESSION) is True
    assert len(_events(store, own_line.EVENT_TAKEN_UP)) == 1
    assert len(_answered(store)) == 1


# ------------------------------------------------------------- the repair


def _tool():
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "repair_738_taken_up.py"
    spec = importlib.util.spec_from_file_location("repair_738_taken_up", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _robot_line(store, text):
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": text,
                           "source": "social", "run_id": f"r-line-{len(text)}"},
                 writer="brain.turn")
    row = store.query("turns", order="id desc", limit=1)[0]
    return int(row["id"]), epoch(row["ts"])


def _flag(store, line_turn, turn, at, *, said_answered=True):
    store.append("ledger", {"source": "social", "json": {
        "event": own_line.EVENT_TAKEN_UP, "at": at, "turn": turn, "run_id": "r",
        "line_turn": line_turn, "agenda": REF, "said_answered": said_answered}},
        writer=own_line.WRITER)


def test_the_repair_reads_the_flags_again_and_unstamps_what_still_stands(store):
    """Three flags as the pre-738 code wrote them: a challenge, a premise
    denial the judgement kept on its curiosity row, and an answer. The
    challenge's reach-out stamp is still in the row; the denial's has
    decayed out."""
    first, at1 = _robot_line(store, "I asked you straight whether the head wobbles bother you.")
    his1, h1 = _his(store, "When did you ask that?", "r-47720")
    second, _ = _robot_line(store, LINE)
    his2, h2 = _his(store, "I don't have a white phone, I only have a black phone.", "r-48140")
    store.set("state", "curiosity.white-phone", {"json": {
        "question": LINE, "status": "resolved", worth.DENIED_FIELD: {"turn": his2, "at": h2}}},
        writer="test")
    third, _ = _robot_line(store, "Did you ever see Michael Caine on stage, or just on film?")
    his3, h3 = _his(store, "Only on film.", "r-48924")
    reach_out.spend(store, now=at1, ref=REF, caller="topic")
    reach_out.answered(store, ref=REF, at=h1)
    _flag(store, first, his1, h1)
    _flag(store, second, his2, h2 + 1.0)
    _flag(store, third, his3, h3, said_answered=False)

    tool = _tool()
    dry = tool.plan(store, since="2000-01-01T00:00:00")
    assert dry["counts"] == [2, 0, 0, 1], dry
    assert dry["stands"] == 1 and dry["said_answered_decayed_out"] == 1
    with pytest.raises(SystemExit):
        tool.apply(store, since="2000-01-01T00:00:00", expect=(1, 0, 0, 1), dry=dry)
    out = tool.apply(store, since="2000-01-01T00:00:00", expect=(2, 0, 0, 1), dry=dry)
    assert out["unstamped"] == 1 and _answered(store) == []
    (row,) = [r for r in store.query("ledger", where={"source": "social"})
              if (r.get("json") or {}).get("event") == tool.EVENT]
    assert [t for _l, t in row["json"]["flags"]["denied"]] == [his1, his2]


# ------------------------------------------- planning's addition: a wake word


#: The live case: the orange line, turn 48972 at 15:42:27Z; his "Robot." (turn
#: 50220) two hours twenty minutes later was flagged taken up (ledger 8290784).
ORANGE_TO_ROBOT_S = 8377.0


def test_his_robot_two_hours_after_the_line_is_no_take_up(store):
    """The take-up is judged on the turn that answers the line, inside the
    binding 725 uses (`cooling.WINDOW_S`); a later turn that only wakes the
    robot is not one. RED on the pre-738 tree: "Robot." carried no subject,
    so it read as an assent and the line was flagged taken up."""
    _line(store, at=_turn_at(store) - ORANGE_TO_ROBOT_S,
          said="That orange on the desk, is it from the bag you brought in this morning?")
    _his(store, "Robot.", "r-50220")
    assert own_line.take_up_run(store, "r-50220", session_id=SESSION) is False
    assert _events(store, own_line.EVENT_TAKEN_UP) == []
    (row,) = _events(store, own_line.EVENT_UNANSWERED)
    assert _answered(store) == [] and _losses(store) == 0.0
    assert own_line.read(store)["outcome"] == own_line.OUTCOME_UNANSWERED, row


@pytest.mark.parametrize("words", ["Robot.", "Hey robot.", "Hi, Robot.", "Good morning, robot."])
def test_a_turn_that_only_wakes_the_robot_is_no_take_up_even_inside_the_binding(store, words):
    _line(store, at=_turn_at(store) - 20.0)
    _his(store, words, "r-wake")
    assert own_line.take_up_run(store, "r-wake", session_id=SESSION) is False
    assert _events(store, own_line.EVENT_TAKEN_UP) == []
    assert own_line.read(store)["outcome"] == own_line.OUTCOME_UNANSWERED


@pytest.mark.parametrize("words", ["Okay.", "Okay, robot.", "Yeah."])
def test_an_assent_inside_the_binding_is_still_a_take_up(store, words):
    """Decision 191: his "yeah" to the line is a take-up; only a bare wake
    word or greeting is not."""
    _line(store, at=_turn_at(store) - 20.0)
    _his(store, words, "r-assent")
    assert own_line.take_up_run(store, "r-assent", session_id=SESSION) is True
