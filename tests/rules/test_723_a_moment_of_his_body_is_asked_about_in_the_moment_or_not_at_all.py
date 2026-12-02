"""BRIEF 723: a moment of his body is asked about in the moment or not at all.

Live 2026-12-01 03:21:59Z, session `reachy`, turn 47892, unprompted at a lull
(run `r3f1f7a392756`, act ledger 8031611): "On another subject. I still don't
know what you were standing up at the desk for. It's the first time I've seen
you do that there, and I only saw it once, so I'm not reading anything into
it." Ryan: "Mundane". His third complaint of the kind, after the window glance
raised a day later (turns 47287, 47360) and the arm across his face (47796).

Part 1 (the report of 723): the item was NOT a passing moment. It was a
worked loom topic (`curiosity.loom-1a22ace9299`, kind "its own state" by
711's rule, `narrat`), raised at 7.2 (a topic's 6.0 for three pieces of work
x joins 1.2); what he heard was its NEWEST FINDING, written 4 h 31 min before
from a camera frame: "The standing-up is the first I have logged at that
desk ...". So the rule here reaches both: a passing-moment ITEM about his body
gets a shelf in minutes, and a FINDING about his body that only the camera
saw is not quoted in the raise's note past the hour. Nothing is deleted.

The record below is the live row, verbatim (question, details, sources); its
instants are the live ones' offsets from the raise, laid on today's clock.
Each test was seen RED on the pre-723 tree (aed3d7550).
"""

from __future__ import annotations

import time

import pytest
from brain.context import sighting
from brain.store import Store

from mind import agenda, cooling, curiosity, residents, worth
from tests.rules.live_state import no_live_state_dir  # noqa: F401

HOUR = 3600.0
MINUTE = 60.0
KEY = "curiosity.loom-1a22ace9299"
#: The raise's wall time, and each live detail's age at it (s): 1796095313.722
#: less each detail's own `ts`.
RAISED_AT = 1796095313.722
QUESTION = ("The robot's internal narrative of being 'narrated' by the house is directly "
            "answered by the human's explanation of hearing people outside, a connection "
            "reinforced by the robot's observation of the human pausing his meal to look "
            "up, signaling a moment of shared awareness or interruption.")
DETAILS = (
    ("His own mute instruction carries its reason in the same breath: \"Work meetings. But "
     "be quiet now, Robot\" (turn 33669). So the mute is keyed to the mic being live for "
     "other people, not to my voice being unwanted, and my Nov 27 note that the mute/be-"
     "quiet split \"is not reliable\" only disproved the hour, not the reason. The loom "
     "wants the arm's position, not the volume.",
     "turn 33669, turn 43104, turn 45933", RAISED_AT - 1796014656.7411897),
    ("His explanation covers the input, not the narration: he says the late voices are "
     "people outside an open window (turn 47122), and when I admitted to narrating an empty "
     "house he answered \"I believe in you\" rather than correcting the habit. So the "
     "sounds have a source and the stories about them still have only me.",
     "turn 47122", RAISED_AT - 1796019554.342012),
    ("The standing-up is the first I have logged at that desk, and it is one sighting, "
     "which is exactly the sample size the headphone rule was built on before I knocked "
     "it down twice.",
     "camera frame 2026-11-30 15:51", RAISED_AT - 1796079068.6197803),
)
#: His three complaints, the robot's own words.
WINDOW = ("Last night you turned toward the window with your headphones on — was that "
          "Allison talking, or something out there?")
ARM = "So what were you doing with your arm across your face?"
SOUND = "What was that sound behind you just now?"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-723.db") as s:
        yield s


def _seed_row(store, now: float, *, standing_age: float | None = None) -> None:
    details, work = [], []
    for text, source, live_age in DETAILS:
        age = (standing_age if source.startswith("camera") and standing_age is not None
               else live_age)
        details.append({"text": text, "source": source, "ts": now - age})
        work.append({"kind": "detail", "pass": str(now - age), "ts": now - age,
                     "chars": len(text), "text": text})
    store.set("state", KEY, {"json": {
        "question": QUESTION, "status": "open", "origin": "loom", "kind": "loom",
        "salience": 0.95, "first_seen": "2026-11-30T04:55:10.745Z", "times": 1,
        "work": work, "details": details, "ask_kind": worth.OWN}}, writer="mind.residents")


# ------------------------------------------------------- the rule, mirrored


def test_the_body_rule_is_720s_mirrored_into_mind():
    """`brain.context` never imports `mind`: 720's caption test is mirrored
    into `mind.worth` word for word and held equal here."""
    for name in ("_BODY", "_MOTION", "_MEAL", "_DESK", "_FUNCTION", "_VOCAB"):
        assert getattr(worth, name) == getattr(sighting, name), name
    captions = ["wipes mouth with arm", "moves toothbrush away from mouth", "stands up",
                "touches his face", "turns head to the left", "leans back in the chair",
                "takes off headphones", "opens the yellow bag of chips", "stretches arms",
                "pauses eating and looks up", "gestures with right hand", ""]
    for c in captions:
        assert worth.body_moment(c) == sighting.body_moment(c), c
    #: the posture words a sentence is read for are 720's own motions
    assert worth._POSTURE <= frozenset(sighting._MOTION)
    assert worth._PARTS <= frozenset(sighting._BODY)


@pytest.mark.parametrize("text,record_origin,body", [
    (WINDOW, "live", True),
    (ARM, "live", True),
    ("Ryan was touching face for the first time I've seen. What was that about?",
     "activity", True),
    ("You leaned back the second you let go of the mouse, so that's either the recording "
     "done or you're done with it for now.", "live", True),
    (SOUND, "live", False),
    ("That noise from the hallway a while ago, was it the door?", "live", False),
    #: a lasting kind is never a body moment, whatever its words
    (QUESTION, "loom", False),
    ("Was Allison standing by the door when you came in?", "live", False),
    ("Is the guitar the one you were sitting with for the song last night?", "live", False),
    #: a thing's words about his posture: a moment of his body, as 720's
    #: caption is (`kind_of_sighting`)
    ("Headphones off and you're standing, which I've never seen you do at that desk.",
     "live", True),
    ("What's the boom arm for, now?", "live", False),
])
def test_a_passing_moment_about_his_body_is_told_from_one_about_the_room(
        text, record_origin, body):
    assert worth.body_of(text, record_origin) is body


# ------------------------------------------------------------- the instance


def test_the_instance_a_finding_of_his_body_four_hours_old_is_not_in_the_raise(store):
    """THE ROW. The topic is still raised on its findings (728: the sourced one first);
    the standing-up, seen once by the camera 4 h 31 min before, is not quoted.
    MUTATION: drop the hour from `worth.finding_let_go` -> it is quoted."""
    now = time.time()
    _seed_row(store, now)
    note = residents.note_for_key(store, KEY)
    #: BRIEF 728: a topic with a sourced detail leads with what it found.
    assert note.startswith("His explanation covers the input")
    assert "standing-up" not in note
    #: nothing deleted: the finding is still on the row, and still its work
    row = (store.get("state", KEY) or {})["json"]
    assert [d["source"] for d in row["details"]][-1] == "camera frame 2026-11-30 15:51"
    assert len(row["work"]) == 3


def test_the_same_finding_in_the_moment_is_quoted(store):
    now = time.time()
    _seed_row(store, now, standing_age=10 * MINUTE)
    assert "standing-up" in residents.note_for_key(store, KEY)


def test_a_finding_he_said_is_quoted_however_old():
    now = time.time()
    said = {"text": "He said he stood up to stretch his legs.", "source": "turn 47122",
            "ts": now - 30 * HOUR}
    seen = {**said, "source": "camera frame 2026-11-30 15:51"}
    assert not worth.finding_let_go(said, now=now)
    assert worth.finding_let_go(seen, now=now)
    assert not worth.finding_let_go({**seen, "ts": now - 30 * MINUTE}, now=now)


# --------------------------------------------------------- the shelf in minutes


def _row(text: str, *, age: float, now: float, origin: str = "live") -> dict:
    return {worth.KIND_FIELD: worth.PASSING, worth.MOMENT_FIELD: now - age,
            worth.BODY_FIELD: worth.body_of(text, origin)}


def test_a_body_moment_clears_a_remark_only_in_the_moment_and_with_something_behind_it():
    """A curiosity's 9.0 against rung 4's cost of 5.0: alone it never clears;
    joined (score 2, x1.2) it clears fresh and not ten minutes on."""
    now = time.time()
    value, cost = agenda.VALUE_BY_ORIGIN["curiosity"], 5.0
    fresh = worth.factor(_row(ARM, age=0.0, now=now), {}, now=now)
    assert fresh["body"] is True and fresh["kind"] == worth.PASSING
    assert value * fresh["product"] < cost
    joined = {worth.JOINS_KEY: {"": {"score": 2, "why": "w"}}}
    got = worth.factor({**_row(ARM, age=0.0, now=now)}, joined, now=now)
    assert value * got["product"] >= cost, got
    later = worth.factor(_row(ARM, age=10 * MINUTE, now=now), joined, now=now)
    assert value * later["product"] < cost, later
    #: the window glance a day later, and this one four hours on: nothing
    assert worth.shelf_factor(worth.PASSING, 4.5 * HOUR, body=True) == 0.0
    assert worth.shelf_factor(worth.PASSING, 20 * HOUR, body=True) == 0.0


def test_a_body_moment_is_let_go_at_an_hour_and_a_sound_keeps_twelve(store):
    now = time.time()
    keys = {}
    for name, text in (("window", WINDOW), ("sound", SOUND)):
        out = curiosity.add(store, text, now=now - 2 * HOUR, origin="live")
        keys[name] = out["key"]
        state = agenda.load(store, now=now)
        agenda.add(state, agenda.Item(subject=out["key"], origin="curiosity",
                                      best_moment=agenda.MOMENT_ANY, why="w",
                                      store_key=out["key"], family=out["key"],
                                      topic_key=cooling.topic_key(text)), now=now)
        assert agenda.save(store, state)
    state = agenda.load(store, now=now)
    rows = {n: next(r for r in state["items"] if r["store_key"] == k) for n, k in keys.items()}
    assert rows["window"][worth.BODY_FIELD] is True and rows["sound"][worth.BODY_FIELD] is False
    assert agenda.due_refusal(state, rows["window"], now=now,
                              moment=agenda.MOMENT_ANY) == worth.DUE_BODY_FADED
    assert agenda.due_refusal(state, rows["sound"], now=now,
                              moment=agenda.MOMENT_ANY) != worth.DUE_FADED
    assert worth.shelf_factor(worth.PASSING, 2 * HOUR) == pytest.approx(
        worth.PASSING_DISCOUNT * 0.5 ** (2 / 12))
    #: still a row on the agenda, and still an open thought
    assert curiosity.is_open((store.get("state", keys["window"]) or {})["json"])


def test_a_row_stamped_before_723_is_read_for_its_body_once(store):
    now = time.time()
    out = curiosity.add(store, WINDOW, now=now - 2 * HOUR, origin="live")
    state = agenda.load(store, now=now)
    agenda.add(state, agenda.Item(subject=out["key"], origin="curiosity",
                                  best_moment=agenda.MOMENT_ANY, why="w",
                                  store_key=out["key"], family=out["key"],
                                  topic_key=cooling.topic_key(WINDOW)), now=now)
    for row in state["items"]:
        row[worth.KIND_FIELD] = worth.PASSING
        row[worth.MOMENT_FIELD] = now - 2 * HOUR
    assert agenda.save(store, state)
    row = next(r for r in agenda.load(store, now=now)["items"] if r["store_key"] == out["key"])
    assert row[worth.BODY_FIELD] is True
