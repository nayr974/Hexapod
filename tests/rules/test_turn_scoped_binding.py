"""The turn is in the binding key, and a contested turn can bind its majority.

Task 34 Part C.2. Two changes that land together, and one argument.

--------------------------------------------------------------------------
THE ARGUMENT
--------------------------------------------------------------------------

Part C keyed `speaker_bindings` on `<speaker_epoch>:<speaker_N>` because the
diarizer's ids were believed to be **session**-positional -- `speaker_1` is
"the first voice on this socket" -- which would make such a row safe for the
life of one socket. **The evidence does not support that, and it does not
support the opposite either:**

* gx10-2's cross-commit probe put two DIFFERENT voices in two separate commits
  of one session, same epoch, and **both came back `speaker_1`** -- three
  times, including with the order reversed.
* this robot's own rows carried the numbering straight ACROSS a boundary at
  least once: turns 38389-38391 of 2026-09-13 read `speaker_1` alone, then a
  split `speaker_2`x6 / `speaker_1`x2, then `speaker_2` **alone** 3.2 s later.
* and of 318 single-voice turns that night, 305 were `speaker_1`, 13 were
  `speaker_2` and one `speaker_3`, so a lone voice is not always number 1.

The true statement is narrower than either: **the id cannot be relied on across
an utterance boundary.** So the key names the turn, which assumes NEITHER
behaviour -- correct if the cache resets at every commit, correct if it never
resets, correct if it resets sometimes.

`adfcd90` is the discriminator that makes the design safe rather than merely
cautious: an **A-B-A clip in ONE commit comes back `1, 2, 1`**, so within a
commit the id is a stable identity handle and not a switch counter.
**Within-utterance attribution is sound; the commit boundary is the only thing
that does not survive.**

The live consequence, and it was not hypothetical: `dfa06817:speaker_1 -> Ryan`
was written at 05:15:02Z from his face at confidence 0.988, and from that
moment it was a **standing map** the next lone speaker on that socket would
have inherited -- a stranger addressed as Ryan. Ryan cleared `name` on that row
and on the older bare-tag one by hand at 05:24:17Z; migration 0014 does the
same to any other copy of the store.
"""

from __future__ import annotations

import json
import time

import pytest
from brain.gateway_voice.diarization import (
    MAJORITY_FRACTION_MIN,
    MAJORITY_WORDS_MIN,
    SpeakerWord,
    reduce_words,
)
from brain.store import Store
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn import binder as binder_mod

asyncio_test = pytest.mark.asyncio

EPOCH = "dfa06817"
SESSION = "reachy"


# --------------------------------------------------------------------------
# the rig
# --------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f["type"] == kind]


class Feed:
    """One `faces.json` the test rewrites between turns, as the camera does."""

    def __init__(self, path) -> None:
        self.path = path

    def show(self, *people: tuple[str, str]) -> None:
        self.path.write_text(json.dumps({
            "ts": time.time(),
            "faces": [{"track_id": i, "status": "known" if label else "unknown",
                       "label": label, "pid": pid, "attentive": True,
                       "bbox": [1, 2, 3, 4], "landmarks": None}
                      for i, (pid, label) in enumerate(people)],
        }))


@pytest.fixture
def feed(tmp_path):
    return Feed(tmp_path / "faces.json")


def engine_for(store, feed, sink=None):
    return RunEngine(
        store=store,
        gateway=None,
        broadcast=sink or Sink(),
        clock=ManualClock(1_000.0),
        face_binder=binder_mod.FaceSpeakerBinder(feed.path),
    )


def turn_of(speaker="speaker_1", *, text="hello", epoch=EPOCH):
    return Turn(text=text, session_id=SESSION, speaker=speaker,
                speaker_epoch=epoch, via="voice")


def keys(store) -> list[str]:
    return [r["key"] for r in store.query("speaker_bindings")]


# --------------------------------------------------------------------------
# THE TEST THAT WOULD HAVE CAUGHT THE ERROR
# --------------------------------------------------------------------------


@asyncio_test
async def test_two_people_tagged_speaker_1_under_one_epoch_bind_to_different_faces(
    store, feed
):
    """The error, stated as a test, and the reason the key carries the turn.

    Two consecutive single-voice turns by two DIFFERENT people, both tagged
    `speaker_1`, on ONE socket -- exactly what gx10-2's cross-commit probe
    produced three times. Under Part C's key these are one row: the second
    person's turn reads the first person's binding and is addressed by their
    name. Under Part C.2 they are two rows, each read by one turn, and each
    names the face that was actually in front of the camera.
    """
    engine = engine_for(store, feed)

    feed.show(("450ed9", "Ryan"))
    first = engine.bind_speaker_to_face(turn_of(), now=time.time(), turn_seq=1)
    feed.show(("77c31a", "Sam"))
    second = engine.bind_speaker_to_face(turn_of(), now=time.time(), turn_seq=2)

    assert first.bound and second.bound
    assert keys(store) == [f"{EPOCH}:1:speaker_1", f"{EPOCH}:2:speaker_1"], (
        "same tag, same epoch, two turns -- and therefore two keys")

    rows = {r["key"]: r for r in store.query("speaker_bindings")}
    assert rows[f"{EPOCH}:1:speaker_1"]["face_id"] == "450ed9"
    assert rows[f"{EPOCH}:2:speaker_1"]["face_id"] == "77c31a", (
        "the FACE is the durable anchor: each turn's speaker is the one face "
        "in view at that turn")
    assert rows[f"{EPOCH}:1:speaker_1"]["name"] == "Ryan"
    assert rows[f"{EPOCH}:2:speaker_1"]["name"] == "Sam"

    assert engine.label_for("speaker_1", EPOCH, 1) == "Ryan"
    assert engine.label_for("speaker_1", EPOCH, 2) == "Sam", (
        "THE FAILURE THIS PREVENTS: under the old key this read 'Ryan', and "
        "the robot would have called Sam by Ryan's name")
    assert engine.label_for("speaker_1", EPOCH, 3) == "speaker_1", (
        "and a third turn inherits nothing at all")


@asyncio_test
async def test_the_same_two_turns_bind_nobody_when_two_faces_are_in_view(store, feed):
    """Unchanged by C.2, and the half that must stay unchanged.

    With two attentive faces and no direction of arrival there is no fact
    saying which of them spoke, only a guess, and a wrong guess writes one
    person's name onto another person's voice. `binder.decide` is the one
    implementation and it still refuses.
    """
    sink = Sink()
    engine = engine_for(store, feed, sink=sink)
    feed.show(("450ed9", "Ryan"), ("77c31a", "Sam"))

    first = engine.bind_speaker_to_face(turn_of(), now=time.time(), turn_seq=1)
    second = engine.bind_speaker_to_face(turn_of(), now=time.time(), turn_seq=2)

    assert first.outcome == binder_mod.CROWD and second.outcome == binder_mod.CROWD
    assert keys(store) == [], "two faces, no DoA, no binding -- on either turn"
    assert sink.of("speaker_relabel") == []
    assert engine.label_for("speaker_1", EPOCH, 1) == "speaker_1"
    assert engine.label_for("speaker_1", EPOCH, 2) == "speaker_1"


@asyncio_test
async def test_one_person_speaking_twice_is_named_on_both_turns(store, feed):
    """The other direction, because a key that cannot be inherited could have
    cost this: he is named on turn 2 not because turn 1's row survived, but
    because his FACE is still there and turn 2 wrote its own row."""
    engine = engine_for(store, feed)
    feed.show(("450ed9", "Ryan"))
    for seq in (1, 2, 3):
        engine.bind_speaker_to_face(turn_of(), now=time.time(), turn_seq=seq)
    assert len(keys(store)) == 3
    assert all(engine.label_for("speaker_1", EPOCH, seq) == "Ryan"
               for seq in (1, 2, 3))


@asyncio_test
async def test_a_binding_made_on_one_turn_is_unreadable_by_the_next(store, feed):
    """The standing map, gone. This is `dfa06817:speaker_1 -> Ryan` with the
    person who inherited it standing in the dark."""
    engine = engine_for(store, feed)
    feed.show(("450ed9", "Ryan"))
    engine.bind_speaker_to_face(turn_of(), now=time.time(), turn_seq=3633)

    # The camera now sees nobody -- the next voice is behind the robot, or on
    # the radio. Nothing binds, and nothing is inherited either.
    feed.show()
    later = engine.bind_speaker_to_face(turn_of(), now=time.time(), turn_seq=3634)
    assert later.outcome == binder_mod.NOBODY
    assert keys(store) == [f"{EPOCH}:3633:speaker_1"]
    assert engine.label_for("speaker_1", EPOCH, 3634) == "speaker_1", (
        "a stranger is a stranger: the robot has no name for this voice")


# --------------------------------------------------------------------------
# within one utterance, the id IS an identity handle
# --------------------------------------------------------------------------


def words(*runs: tuple[str, int]) -> list[SpeakerWord]:
    """`runs` of `(speaker, n_words)` laid end to end, 0.2 s apart."""
    out: list[SpeakerWord] = []
    at = 0.0
    for speaker, count in runs:
        for _ in range(count):
            out.append(SpeakerWord(word="x", speaker=speaker, start=at, end=at + 0.1))
            at += 0.2
    return out


def test_a_multi_voice_turn_attributes_each_part_by_its_id_within_the_turn():
    """`adfcd90`: an A-B-A clip in one commit comes back `1, 2, 1`.

    So A's two runs are ONE person and not two, and the parts of the utterance
    are attributed to their speakers by the id, within the utterance. That is
    the one job the voice id does, and this is the evidence that licenses it.
    """
    result = reduce_words(words(("speaker_1", 8), ("speaker_2", 6), ("speaker_1", 4)))
    assert dict(result.counts) == {"speaker_1": 12, "speaker_2": 6}, (
        "A-B-A is two speakers, not three: the id is an identity handle inside "
        "the commit, not a counter that ticks at every change")
    assert result.split is True
    assert [entry["spk"] for entry in result.speakers] == ["speaker_1", "speaker_2"], (
        "dominant first, as the contract's `speakers` array wants it")
    assert result.speakers[0]["talk_s"] == pytest.approx(1.2)
    assert result.speakers[1]["talk_s"] == pytest.approx(0.6), (
        "and each part's talk time lands on its own speaker")


# --------------------------------------------------------------------------
# the majority rule: the bars, and that EACH of them can refuse alone
# --------------------------------------------------------------------------


def test_the_bars_are_where_the_module_says_they_are():
    assert (MAJORITY_FRACTION_MIN, MAJORITY_WORDS_MIN) == (0.75, 5)


def test_the_live_turn_that_bound_nobody_now_binds_her():
    """`{speaker_2: 27, speaker_1: 3}`, fraction 0.9 -- a real turn of
    2026-09-13 that D.2's rule refused.

    Twenty-seven words against a three-word interjection is one person
    talking. Under the old rule it bound nobody and she went unnamed.
    """
    result = reduce_words(words(("speaker_2", 27), ("speaker_1", 3)))
    assert result.speaker == "speaker_2"
    assert result.split is True, "it is still a contested turn and still says so"
    assert result.majority == "speaker_2"
    assert result.majority_fraction == pytest.approx(0.9)
    assert dict(result.counts) == {"speaker_2": 27, "speaker_1": 3}


def test_a_split_that_fails_both_bars_binds_nobody():
    """4 against 3: fraction 0.571, count 4. Neither bar is met."""
    result = reduce_words(words(("speaker_1", 4), ("speaker_2", 3)))
    assert result.speaker is None
    assert result.majority == "speaker_1"
    assert result.majority_fraction < MAJORITY_FRACTION_MIN
    assert dict(result.counts)["speaker_1"] < MAJORITY_WORDS_MIN


def test_the_fraction_bar_can_refuse_on_its_own():
    """6 against 4: the COUNT bar is cleared (6 >= 5) and the share is 0.6.

    Without this test the fraction bar could be dead -- every case the count
    bar refuses would also fail the share, and every test would still pass.
    """
    result = reduce_words(words(("speaker_1", 6), ("speaker_2", 4)))
    assert dict(result.counts)["speaker_1"] >= MAJORITY_WORDS_MIN, "the count bar is MET"
    assert result.majority_fraction == pytest.approx(0.6)
    assert result.majority_fraction < MAJORITY_FRACTION_MIN
    assert result.speaker is None, "and the share alone refuses it"


def test_the_count_bar_can_refuse_on_its_own():
    """4 against 1: the SHARE bar is cleared (0.8 >= 0.75) and the count is 4.

    The mirror of the test above, and the reason both are here: a fraction
    computed over five words is not evidence that one person held the turn.
    """
    result = reduce_words(words(("speaker_1", 4), ("speaker_2", 1)))
    assert result.majority_fraction == pytest.approx(0.8)
    assert result.majority_fraction >= MAJORITY_FRACTION_MIN, "the share bar is MET"
    assert dict(result.counts)["speaker_1"] < MAJORITY_WORDS_MIN
    assert result.speaker is None, "and the count alone refuses it"


def test_the_bars_are_inclusive_at_exactly_the_bar():
    """`>=` on both, so the edge binds. 15 against 5 is 0.75 exactly."""
    edge = reduce_words(words(("speaker_1", 15), ("speaker_2", 5)))
    assert edge.majority_fraction == pytest.approx(0.75)
    assert edge.speaker == "speaker_1"
    five = reduce_words(words(("speaker_1", 5), ("speaker_2", 1)))
    assert dict(five.counts)["speaker_1"] == MAJORITY_WORDS_MIN
    assert five.speaker == "speaker_1"


def test_a_tie_binds_nobody_however_long_it_is():
    result = reduce_words(words(("speaker_1", 20), ("speaker_2", 20)))
    assert result.majority is None and result.speaker is None
    assert result.majority_fraction == 0.0
    assert result.split is True


# --------------------------------------------------------------------------
# and the single-voice turn is untouched, which is the expensive half
# --------------------------------------------------------------------------


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5, 6, 7])
def test_a_single_voice_turn_binds_at_any_length(count):
    """168 of 318 single-speaker turns on 2026-09-13 were under five words --
    36 of one, 47 of two, 40 of three, 45 of four. A uniform five-word bar
    would refuse 53% of this robot's clean attributions to fix one contested
    turn, so the bars apply to the CONTESTED case only.

        sqlite3 hexapod.db "select json_extract(json,'\\$.speakers.words')
          from ledger where source='gateway'
          and json_extract(json,'\\$.event')='turn_marks'"
    """
    result = reduce_words(words(("speaker_1", count)))
    assert result.speaker == "speaker_1"
    assert result.split is False
    assert result.majority_fraction == pytest.approx(1.0)


# --------------------------------------------------------------------------
# the split is recorded in BOTH cases
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("runs", "bound"),
    [((("speaker_2", 27), ("speaker_1", 3)), "speaker_2"),   # binds
     ((("speaker_1", 6), ("speaker_2", 4)), None),           # refused on share
     ((("speaker_1", 4), ("speaker_2", 1)), None)],          # refused on count
)
def test_the_split_is_recorded_whether_or_not_it_bound(runs, bound):
    """Counts, fraction and talk seconds ride on the `turn_marks` row either
    way, so the bars can be argued with from the rows rather than from memory.

    `session._speaker_block` is the shape that reaches the ledger; it is built
    from exactly these fields.
    """
    from brain.gateway_voice.session import _speaker_block

    result = reduce_words(words(*runs))
    assert result.speaker == bound
    block = _speaker_block(result)
    assert block["speaker"] == bound
    assert block["split"] is True
    assert block["majority"] == runs[0][0]
    assert block["words"] == {spk: n for spk, n in runs}
    assert set(block["talk_s"]) == {spk for spk, _ in runs}
    assert block["majority_fraction"] == pytest.approx(
        runs[0][1] / sum(n for _, n in runs), abs=5e-4)
    assert block["turn"] is not None
