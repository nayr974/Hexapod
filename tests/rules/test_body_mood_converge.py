"""TASK 43 PART B.4: the converge push's mood frame, and the key it reads.

THE FAULT. `ConvergeState._mood_frame` read `state.mood`. The only writer of a
mood row is the mind's mood tick, and it writes `state.mind.mood`
(`mind/src/mind/mood.py:56`). The `state` table holds `mind.mood` and has no
`mood` row, so the converge push has never carried a mood frame since the mind
landed -- the reader-with-no-writer fault CLAUDE.md records twice already
(task 34's `pcm_sec`, task 35's `present_duration_s`), which is why the first
test below writes through the WRITER's own function and constant rather than
a string a test author chose.

The field names were wrong in the same way: `at` for `updated_at`, `dominant`
for `suggested_emotion`, and a top-level `intensity` that the mood state has
never had (it lives on the episode, `mood.py:711`, exactly where
`prosody.py:64-71` picked it out of).
"""

from __future__ import annotations

import pytest
from brain.body.server import ConvergeState
from brain.context.self_block import MOOD_KEY
from brain.row_keys import MOOD_STATE_KEY
from brain.store import Store
from mind.common import write_state
from mind.mood import STATE as MOOD_WRITER_STATE
from mind.mood import WRITER as MOOD_WRITER

NOW = 1_800_000_000.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


def write_mood(store, *, updated_at: float = NOW, intensity: float = 0.62) -> None:
    """One mood row, written the way `mind.mood.tick` writes it (`mood.py:1252`)."""
    write_state(
        store,
        MOOD_WRITER_STATE,
        {
            "valence": 0.31,
            "arousal": 0.44,
            "suggested_emotion": "curious",
            "episodes": {"curious": {"intensity": intensity, "nuance": "", "at": updated_at}},
            "updated_at": updated_at,
            "version": 1,
        },
        writer=MOOD_WRITER,
    )


def test_the_reader_and_the_writer_share_one_key() -> None:
    """CLAUDE.md: "a reader and a writer share the key as one constant, never
    as two strings". Three strings is what it was."""
    assert MOOD_STATE_KEY == MOOD_WRITER_STATE
    assert MOOD_KEY == MOOD_STATE_KEY


def test_the_converge_push_carries_the_mood_the_mind_wrote(store) -> None:
    """Contract 2.1 step 1, against the row the mind actually writes."""
    write_mood(store)
    converge = ConvergeState(store, clock=lambda: NOW)

    pushed = converge.frames()

    assert [f["type"] for f in pushed] == ["mood", "mute", "beeps"]
    mood = pushed[0]
    assert mood["dominant"] == "curious", "rule 35's `suggested_emotion`"
    assert mood["intensity"] == 0.62, "the dominant episode's own intensity"
    assert mood["valence"] == 0.31
    assert mood["arousal"] == 0.44
    # Contract 4.5 / section 5: built by `v2.build_mood`, which stamps `ts`.
    assert mood["ts"], "the frame comes from the contract's own producer"


def test_a_mood_older_than_thirty_five_minutes_is_not_pushed(store) -> None:
    """`prosody.py:29`, on the row's own stamp rather than a file's mtime."""
    write_mood(store, updated_at=NOW - (36 * 60))
    converge = ConvergeState(store, clock=lambda: NOW)
    assert [f["type"] for f in converge.frames()] == ["mute", "beeps"]


def test_a_neutral_mood_still_pushes_and_clears_the_held_pose(store) -> None:
    """`prosody.py:58-62`: "`dominant` may be None on a fresh-but-neutral
    mood: that explicitly clears any held ambient pose"."""
    write_state(
        store,
        MOOD_WRITER_STATE,
        {"valence": 0.28, "arousal": 0.3, "suggested_emotion": "", "episodes": {},
         "updated_at": NOW},
        writer=MOOD_WRITER,
    )
    mood = ConvergeState(store, clock=lambda: NOW).frames()[0]
    assert mood["type"] == "mood"
    assert mood["dominant"] is None
    assert mood["intensity"] == 0.0
