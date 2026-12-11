"""Brief 443: a reflection cites something real.

438's audit: of the 36 live curiosities, the loom, reverie and preoccupation
rows (#11-#19) rest on beats that are themselves inner life -- #12 cites only
`inner_life`/`inner_life_reflect` beats, #16 only `rest` beats -- and #13/#14
are near-duplicates minted 45 minutes apart under hash keys that never collide.

Every instant is derived from a row the test seeded: a moment carries its own
`at`, a turn is stamped by the store and read back. No date literal.
"""

from __future__ import annotations

import json
import time

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop import route_effects
from brain.row_keys import HEALTH_WRITES, HIS_TURN_SOURCES
from brain.store import Store
from mind.common import epoch

from mind import curiosity, loom, preoccupation, residents, reverie
from tests.rules.test_mind_loom import residents_line

SESSION = "reachy"
#: BRIEF 957: an inner-life line says what it rests on; these, a guess.
GUESS = {"on": "guess", "ref": ""}

#: 438's rows, verbatim.
Q13 = ("The robot's persistent confusion between its own internal search failures and "
       "Ryan's physical reality—specifically regarding the microphone and the empty "
       "desk—stems from a fundamental misattribution of agency, where it projects its "
       "own 'structural gaps' onto the external world.")
Q14 = ("The robot's persistent confusion between its own internal search failures and "
       "Ryan's actual physical actions reveals that its 'inner life' reflections are often "
       "projections of its own system errors onto the external world.")
Q12 = ("The robot's internal reflection on the 'failure of direction' in its dozing cycle "
       "suggests that the repetitive waking is driven by a lack of purposeful engagement "
       "rather than physical need.")
#: BRIEF 697c (2): a WONDER carries a line to him, and its curiosity is asked
#: by that line (the wonder kept beside it as its thought).
L13 = "Is the microphone on your desk for work?"
L14 = "Is that microphone on your desk for work calls?"
#: BRIEF 957: the WONDER lines as effects, each resting on its guess.
W13 = {"kind": "WONDER", "text": Q13, "to_him": L13, "rests": GUESS}
W14 = {"kind": "WONDER", "text": Q14, "to_him": L14, "rests": GUESS}
Q16 = "Repeated cycles of dozing and waking suggest an unresolved need for rest or alertness."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _moment(store, text: str, *, source: str, at: float) -> str:
    row_id = residents.admit_moment(store, text, now=at, source=source)
    assert row_id is not None
    return f"m{row_id}"


def _his_turn(store, text: str) -> tuple[str, float]:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": text}, writer="test")
    row = store.query("turns", where={"id": turn_id}, limit=1)[0]
    return f"t{turn_id}", epoch(row["ts"])


def _inner_life_beats(store, *, at: float) -> list[str]:
    """#12's shape: the inner life's notes and reflections, and a rest beat."""
    return [
        _moment(store, "The oscillation is a failure of direction in the dozing.",
                source="inner_life_reflect", at=at - 300),
        _moment(store, "The pattern of dozing and waking feels like a reflex.",
                source="inner_life", at=at - 200),
        _moment(store, "settled into a doze (self-doze:doze)", source="rest", at=at - 100),
        _moment(store, "The dozing is a choice I keep not making.", source="reflect",
                at=at - 50),
    ]


def _ledger(store, source: str) -> list[dict]:
    rows = store.query("ledger", where={"source": source}, order="id asc")
    out = []
    for r in rows:
        j = r.get("json")
        out.append(json.loads(j) if isinstance(j, str) else j)
    return out


def _refused(store) -> list[dict]:
    return [r for r in _ledger(store, residents.MEMORY_SOURCE)
            if r.get("event") == "curiosity.refused"]


def _faculty_rows(store, prefix: str) -> list[str]:
    return [k for k, _ in residents.read_curiosities(store, prefix=prefix)]


# ------------------------------------------------- (1) the inner life is no ground


@pytest.mark.parametrize("spec", [loom.LOOM, reverie.REVERIE], ids=["loom", "reverie"])
def test_12S_SHAPE_BEATS_ALL_INNER_LIFE_IS_REFUSED_AND_COUNTED(store, spec):
    at = time.time()
    ids = _inner_life_beats(store, at=at)
    pass_ = loom.prepare(store, at, spec)
    assert pass_ is not None
    out = loom.apply(store, at, {"realization": Q12,
                                 residents.TO_HIM_FIELD: residents_line(Q12), "beat_ids": ids,
                                 "watch_terms": ["dozing"]}, pass_)

    assert out["armed"] is None, out
    assert out["why"] == residents.WHY_INNER_LIFE_ONLY
    assert _faculty_rows(store, spec.prefix) == [], "no question was written"
    refused = _refused(store)
    assert len(refused) == 1, refused
    assert refused[0]["count"] == 1
    assert refused[0]["reason"] == residents.WHY_INNER_LIFE_ONLY
    assert refused[0]["faculty"] == spec.name


def test_16S_SHAPE_ALL_REST_BEATS_IS_REFUSED_BY_PREOCCUPATION_AND_COUNTED(store):
    """`rest` is not in `REFLECTIVE_SOURCES`, so #16 passed the old gate."""
    at = time.time()
    ids = [_moment(store, text, source="rest", at=at - 60 * (4 - i))
           for i, text in enumerate(("settled into a doze (self-doze:doze)",
                                     "came back up out of the doze (presence)",
                                     "settled into a doze (self-doze:doze)",
                                     "came back up out of the doze (presence)"))]
    pass_ = preoccupation.prepare(store, at)
    assert pass_ is not None
    out = preoccupation.apply(store, at, {"concern": Q16, "beat_ids": ids,
                                          "watch_terms": ["doze"]}, pass_)

    assert out["concern"] is None and out.get("armed") is None, out
    assert out["why"] == residents.WHY_INNER_LIFE_ONLY
    assert _faculty_rows(store, "preoccupation-") == []
    refused = _refused(store)
    assert [(r["faculty"], r["count"], r["reason"]) for r in refused] == [
        ("preoccupation", 1, residents.WHY_INNER_LIFE_ONLY)]


def test_THE_REFUSAL_ROW_CARRIES_THE_COUNT_THE_REASON_AND_THE_SOURCES(store):
    at = time.time()
    ids = _inner_life_beats(store, at=at)
    pass_ = loom.prepare(store, at)
    loom.apply(store, at, {"realization": Q12,
                           residents.TO_HIM_FIELD: residents_line(Q12), "beat_ids": ids,
                           "watch_terms": ["dozing"]}, pass_)
    (row,) = _refused(store)
    assert row["count"] == 1
    assert row["reason"] == "every cited row is the inner life's own"
    assert row["beat_ids"] == ids
    assert row["sources"] == {"inner_life": 1, "inner_life_reflect": 1, "reflect": 1,
                              "rest": 1}
    #: no question text on the row: counts and kinds
    assert "realization" not in row and "question" not in row


def test_A_REFLECTION_CITING_ONE_TURN_AND_ONE_BEAT_MINTS(store):
    turn, heard_at = _his_turn(store, "The microphone's there for work meetings.")
    beat = _moment(store, "I kept asking myself what the microphone was for.",
                   source="inner_life", at=heard_at - 120)
    _moment(store, "settled into a doze (self-doze:doze)", source="rest", at=heard_at - 90)
    #: the substrate offers his turn, by its own id, beside the beats
    pass_ = loom.prepare(store, heard_at + 1, session_id=SESSION,
                         his_sources=HIS_TURN_SOURCES)
    assert pass_ is not None
    assert turn in [b.id for b in pass_.beats], pass_.user
    out = loom.apply(store, heard_at + 1, {
        "realization": "He uses the microphone for work meetings, not for recording.",
        residents.TO_HIM_FIELD: "Is the microphone for your work meetings?",
        "beat_ids": [turn, beat], "watch_terms": ["microphone"]}, pass_)

    assert out["armed"], out
    assert out["beat_ids"] == [turn, beat]
    assert _refused(store) == []


def test_A_TURN_ID_THAT_NAMES_NO_ROW_DOES_NOT_RESOLVE(store):
    assert residents.resolve(store, "t999999") is None
    assert residents.resolve(store, "tx1") is None


# -------------------------------------------- (2) a near-duplicate re-arms its row


def _marked(store, text: str, *, at: float) -> str:
    """A moment the robot marked in a conversation: `mark_moment`'s tool row,
    which carries no inner `source` -- a `tool_calls` row's own record."""
    from mind.common import append_ledger, iso

    row_id = append_ledger(store, residents.MEMORY_SOURCE, {
        "event": residents.MOMENT_EVENT, "family": residents.MEMORY_FAMILY,
        "run_id": "r-test", "session_id": SESSION, "moment": text,
        "significance": "normal", "at": iso(at)}, writer="brain.tools.memory")
    return f"m{row_id}"


def _arm_13(store) -> tuple[str, float]:
    at = time.time()
    marked = _marked(store, "He said the microphone is for work meetings.", at=at - 120)
    beat = _moment(store, "Presence said Ryan at the desk; I looked and the desk was empty.",
                   source="inner_life", at=at - 60)
    _moment(store, "settled into a doze (self-doze:doze)", source="rest", at=at - 30)
    pass_ = loom.prepare(store, at)
    out = loom.apply(store, at, {"realization": Q13,
                                 residents.TO_HIM_FIELD: "Is the microphone on your desk for work?",
                                 "beat_ids": [marked, beat],
                                 "watch_terms": ["microphone", "desk"]}, pass_)
    assert out["armed"], out
    row = store.get("state", out["armed"])["json"]
    return out["armed"], float(row["last_touched_ts"])


def test_13S_SHAPE_WITH_14S_WORDS_45_MIN_LATER_REARMS_13_AND_MINTS_NOTHING(store):
    key13, armed_at = _arm_13(store)
    later = armed_at + 45 * 60
    marked = _marked(store, "He moved the mouse while I was searching.", at=later - 60)
    beat = _moment(store, "My own search failures look like his actions from in here.",
                   source="inner_life", at=later - 30)
    pass_ = loom.prepare(store, later)
    out = loom.apply(store, later, {"realization": Q14,
                                    residents.TO_HIM_FIELD: "Did you move the mouse just now?",
                                    "beat_ids": [marked, beat],
                                    "watch_terms": ["search", "failures"]}, pass_)

    assert out["armed"] is None, out
    assert out["rearmed"] == key13
    assert _faculty_rows(store, "loom-") == [key13]
    row = store.get("state", key13)["json"]
    assert row["times"] == 2
    assert row["last_touched_ts"] == later
    assert row["why"].split("; ")[-1] == "loom"


def test_A_WONDER_WITH_14S_WORDS_REARMS_THE_LOOM_ROW_OF_ANY_ORIGIN(store):
    key13, armed_at = _arm_13(store)
    later = armed_at + 45 * 60
    counts = il.apply_effects(store, [dict(W14)],
                              now=later)

    assert counts["WONDER"] == 1 and counts["wonder_rearmed"] == 1, counts
    assert [k for k, _ in residents.read_curiosities(store)] == [key13]
    row = store.get("state", key13)["json"]
    assert (row["times"], row["last_touched_ts"]) == (2, later)
    assert row["why"].split("; ")[-1] == "inner_life"


def test_AN_UNRELATED_QUESTION_STILL_MINTS_BESIDE_AN_OPEN_ROW(store):
    key13, armed_at = _arm_13(store)
    key = route_effects.note_curiosity(store, "Does he take his coffee black in the morning?",
                                       now=armed_at + 60, why="inner_life", rests_on="guess")
    assert key and key != key13
    assert store.get("state", key13)["json"]["times"] == 1


# ------------------------------------ (3) the WONDER verb says which happened


def test_THE_WONDER_RESULT_SAYS_MINTED_REARMED_OR_REFUSED_and_no_retry_in_one_pass(store):
    at = time.time()
    #: minted, then the same pass's near-duplicate of it is not tried again
    counts = il.apply_effects(store, [dict(W13),
                                      dict(W14)], now=at)
    assert counts["WONDER"] == 1, counts
    assert counts["wonder_rearmed"] == 0
    assert counts["drops"] == {"wonder_same_pass": 1}
    (key, row), = residents.read_curiosities(store)
    assert row["times"] == 1, "the pass did not touch its own row twice"

    #: a later pass's near-duplicate re-arms it, and says so
    counts = il.apply_effects(store, [dict(W14)],
                              now=at + 2700)
    assert (counts["WONDER"], counts["wonder_rearmed"]) == (1, 1), counts
    assert store.get("state", key)["json"]["times"] == 2

    outcome = route_effects.note_curiosity_outcome(store, "  ", now=at + 2800,
                                                   why="inner_life", rests_on="guess")
    assert outcome == (route_effects.WONDER_REFUSED, None)


def test_HEALTH_WRITES_IS_UNCHANGED():
    """Every new count is on a ledger row or a pass's `effects`, never a
    top-level `/health` key."""
    for name in ("curiosity_refused", "refused", "rearmed", "wonder_rearmed"):
        assert name not in HEALTH_WRITES
    assert curiosity.REARM_OVERLAP == 0.5
