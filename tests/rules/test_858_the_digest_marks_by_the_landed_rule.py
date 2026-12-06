"""BRIEF 858: the digest marks a day gated before 843 by the LANDED rule.

personality.md 7.3 (853's digest) and 3.2. `becoming.refused_by_843`
replayed 843's own rule (a line after a cut reply, or after his one answer,
refused), which 843b removed. It now replays the landed rule
(`mind.overheard`): a canned line moves no window; inside an open
conversation only a known person named, a second voice in a room of more
than one, or the doubt reaching its level (843c) refuses a line.

mind imports no part of brain, so `mind.overheard` holds copies of the
pieces of the rule it needs; each is held to its owner here.

Red on main: `mind.overheard` does not exist there, and `refused_by_843`
takes none of the rule's other inputs.
"""
from __future__ import annotations

import datetime as _dt

import pytest
from brain.context.canned import CANNED_LINES
from brain.social import addressing, known_names, question_floor
from brain.social import doubt as brain_doubt
from brain.turn.gates import GateConfig

from mind import becoming

T0 = _dt.datetime(2026, 12, 2, 20, 0, tzinfo=_dt.UTC).timestamp()
LOST = "Sorry, I lost that. Could you say it again?"


def iso(at: float) -> str:
    return _dt.datetime.fromtimestamp(at, _dt.UTC).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z")


class Day:
    """A day's live-session turns and voice gate rows, as the rows read."""

    def __init__(self) -> None:
        self.turns: list[dict] = []
        self.gates: list[dict] = []
        self.n = 0

    def his(self, at: float, text: str, why: str = "open", speaker: str = "speaker_1",
            **floor) -> int:
        self.n += 1
        self.turns.append({"id": self.n, "ts": iso(at), "role": "user", "source": "voice",
                           "text": text, "speaker": speaker, "speaker_epoch": "e1",
                           "run_id": f"r{self.n}", "session_id": "reachy"})
        self.gates.append({"at": at + 0.01, "kind": "gate", "trigger": "voice",
                           "speaker": speaker, "admit": True,
                           "detail": {"addressing": {"why": why}, "floor": floor}})
        return self.n

    def robot(self, at: float, text: str, *, to: int | None, outcome: str = "spoken",
              spoken_ms: int = 2000) -> int:
        self.n += 1
        self.turns.append({"id": self.n, "ts": iso(at), "role": "assistant", "text": text,
                           "speech_outcome": outcome, "spoken_ms": spoken_ms,
                           "run_id": f"r{to}" if to else None, "session_id": "reachy"})
        return self.n

    def refused(self, **kw) -> frozenset[int]:
        return becoming.refused_by_843(self.turns, self.gates, **kw)


def test_a_line_after_a_cut_reply_is_not_marked_overheard():
    """843 refused the line after a reply he talked over; his barge-in is
    him talking to it (843b), so the line is his."""
    day = Day()
    first = day.his(T0, "Reachy, are you there?", why="name")
    day.robot(T0 + 1.0, "I'm here. What's up?", to=first)
    after = day.his(T0 + 5.0, "Can you check the printer for me?")
    day.robot(T0 + 6.0, "Checking the printer now, one", to=after, outcome="cut",
              spoken_ms=900)
    barge = day.his(T0 + 7.0, "No, the other printer, the one in the office.")
    assert barge not in day.refused(), day.refused()


def test_a_line_naming_a_known_other_person_is_marked():
    """"Can't hear you, Allison." calls a person it knows: overheard. A name
    it does not know ("Sorichi", its own misheard) is not evidence."""
    day = Day()
    first = day.his(T0, "Reachy, are you there?", why="name")
    day.robot(T0 + 1.0, "I'm here.", to=first)
    allison = day.his(T0 + 5.0, "Can't hear you, Allison.")
    sorichi = day.his(T0 + 8.0, "I don't think there were two of them, Sorichi.")
    refused = day.refused(known=frozenset({"allison"}))
    assert allison in refused
    assert sorichi not in refused


def test_a_run_of_unfitting_lines_past_the_doubt_level_is_marked_from_the_close_on():
    """Each line off the robot's subject adds to the doubt; at the level the
    conversation closes, and that line and what follows are overheard until
    something direct (its name) opens it again."""
    day = Day()
    first = day.his(T0, "Reachy, tell me about otters.", why="name")
    day.robot(T0 + 1.0, "Otters hold hands while sleeping in kelp forests.", to=first)
    one = day.his(T0 + 6.0, "My car battery died this morning again.")
    day.robot(T0 + 7.0, "Otters hold hands so they never drift apart.", to=one)
    two = day.his(T0 + 12.0, "Somebody should repaint the garage door.")
    day.robot(T0 + 13.0, "Sea otters wrap themselves in kelp at night.", to=two)
    three = day.his(T0 + 18.0, "The spreadsheet totals look completely wrong.")
    day.robot(T0 + 19.0, "Otters also keep favourite rocks.", to=three)
    four = day.his(T0 + 24.0, "Grab the blue folder from the kitchen.")
    named = day.his(T0 + 30.0, "Reachy, what were you saying?", why="name")
    refused = day.refused(doubt_lines=3)
    assert one not in refused and two not in refused
    assert three in refused and four in refused, refused
    assert named not in refused


def test_a_game_chat_line_with_a_canned_robot_line_before_it_stays_overheard():
    """The lost line moves no window: past the window from the robot's last
    real reply the conversation is closed and the room line is overheard.
    Inside that window a line is still his (the lost line refuses nothing)."""
    day = Day()
    first = day.his(T0, "Hello robot.", why="name")
    day.robot(T0 + 1.0, "Hey. Good to hear you.", to=first)
    inside = day.his(T0 + 6.0, "Okay, I'll join, see you in the game.")
    day.robot(T0 + 7.0, LOST, to=inside)
    late = T0 + 3.0 + addressing.REPLY_WINDOW_S + 10.0
    chat = day.his(late, "Grab the one on the left.")
    day.robot(late + 1.0, LOST, to=chat)
    refused = day.refused()
    assert chat in refused
    assert inside not in refused


def test_a_line_843_gated_stops_the_replay():
    """A gate row carrying `renewal` was gated by 843 or after it: nothing
    from it on is replayed."""
    day = Day()
    first = day.his(T0, "Hello robot.", why="name")
    day.robot(T0 + 1.0, LOST, to=first)
    day.his(T0 + 200.0, "Grab the one on the left.")
    day.gates[-1]["detail"]["addressing"]["renewal"] = "his"
    assert day.refused() == frozenset()


# ------------------------------------------------- the copies held to their owners


def test_the_copies_equal_their_owners():
    from mind import overheard

    assert overheard.REPLY_WINDOW_S == addressing.REPLY_WINDOW_S
    assert overheard.ROBOT_NAMES == GateConfig().addressing_openers
    assert overheard.ROSTER_CANNOT_TELL == addressing.ROSTER_CANNOT_TELL
    assert overheard.OTHER_CALL_NOT_NAMES == addressing.OTHER_CALL_NOT_NAMES
    assert overheard.DOUBT_LINE == brain_doubt.LINE
    assert overheard.DOUBT_HALF_LINE == brain_doubt.HALF_LINE
    assert overheard.DOUBT_LINES == brain_doubt.DOUBT_LINES
    assert overheard.DOUBT_LINES_MIN == brain_doubt.DOUBT_LINES_MIN
    assert overheard.FLOOR_SCAN == question_floor.SCAN
    assert overheard.ENDED_EDGES == question_floor.ENDED_EDGES
    assert becoming.CANNED_LINES == CANNED_LINES
    for args in ((0.0, None, 5.0), (1.0, 0.0, 10.0), (2.4, 3.0, 60.0), (1.0, 0.0, 500.0)):
        assert overheard.eased(*args) == brain_doubt.eased(*args, addressing.REPLY_WINDOW_S)
    for d in (1.0, 1.5, 2.49, 2.5, 3.6):
        assert overheard.at_level(d, 3) == brain_doubt.at_level(d, 3)


@pytest.mark.parametrize("text", [
    "Can't hear you, Allison.", "Hey Allison, over here.", "I don't think so, Sorichi.",
    "Can't hear you, Reachy.", "Nice, that was close.", "Okay, man.", "Thanks, Alec!",
])
def test_the_calling_positions_equal_their_owner(text):
    from mind import overheard

    assert overheard.other_call(text) == addressing.other_call(
        text, GateConfig().all_names)


def test_who_it_knows_equals_its_owner():
    from mind import overheard

    labelled = [{"key": "id:Neil", "label": "Neil"}, {"key": "id:Ryan", "label": "Ryan"}]
    people = {"people": {"allison": {"display": "Allison", "aliases": []},
                         "alec": {"display": "Alec", "aliases": ["Alex"]},
                         "reachy": {"display": "Reachy", "aliases": ["Richie", "robot"]},
                         "someone": {"display": "someone"}}}
    names = GateConfig().addressing_openers
    assert overheard.known_from(labelled=labelled, people=people) == known_names.from_rows(
        labelled=labelled, people=people, robot_names=names)


def _rows():
    return [
        {"id": 1, "role": "user", "source": "voice", "text": "Reachy, tell me about otters.",
         "speaker": "speaker_1", "speaker_epoch": "e1", "run_id": "r1"},
        {"id": 2, "role": "assistant", "speech_outcome": "spoken", "run_id": "r1",
         "text": "Otters hold hands while sleeping in kelp forests. Want another?"},
    ]


@pytest.mark.parametrize("text,age", [
    ("Yes, the otters please.", 3.0), ("My car battery died this morning again.", 3.0),
    ("Sure.", 3.0), ("My car battery died this morning again.", 200.0),
])
def test_the_floor_reading_equals_its_owner(text, age):
    from mind import overheard

    rows = _rows()
    if age > 100:
        rows[1]["text"] = rows[1]["text"].replace(" Want another?", "")
    mine = overheard.floor(rows, text=text, speaker="speaker_1", speaker_epoch="e1",
                           n_present=1, ended=(), age_s=age, lexicon=None,
                           canned=becoming.is_canned)
    owner = question_floor.floor(rows, text=text, speaker="speaker_1", speaker_epoch="e1",
                                 n_present=1, ended=(), age_s=age)
    assert mine == owner[:2]
