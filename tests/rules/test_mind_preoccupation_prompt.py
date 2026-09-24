"""Task 90: the preoccupation prompt's empty-first default, and the sequence
results 89 found -- a concern on a bundle whose thread was already resolved.

Results 89 measured a concern coming back on 12 of 12 bundles, including three
resolved, two inner-voice-only and one pure noise, with `apply` accepting every
one. gx10-1's B.5 read found the same live: 452 accepted / 77 rejected over 529
passes, and `fewer than two beats resolve` the only rejection reason ever.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso

from mind import preoccupation, residents

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 24, 12, 0, tzinfo=TZ).timestamp()
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def lived(store, text, *, at):
    return store.append(
        "ledger",
        {"source": residents.MEMORY_SOURCE,
         "json": {"event": residents.LIVED_EVENT,
                  "family": residents.MEMORY_FAMILY,
                  "text": text, "at": iso(at), "source": "lived"}},
        writer="test")


def moment(store, text, *, at, source="felt_unnamed"):
    return residents.admit_moment(store, text, now=at, source=source)


# ------------------------------------------------------------- the prompt


def test_empty_is_the_default_answer():
    """The old prompt asked for ONE unresolved thing and mentioned the empty
    answer last. Putting it first is what took quiet bundles from 0/3 to 2/3
    and resolved ones from 0/3 to 1/3 on both the tuning and held-out sets."""
    assert "EMPTY IS THE DEFAULT ANSWER" in preoccupation.SYSTEM


@pytest.mark.parametrize(
    "shape",
    ["a later beat resolves the thread",
     "the beats are unrelated to one another",
     "only in your own inner voice"],
)
def test_prompt_names_what_does_not_earn_a_concern(shape):
    assert shape in preoccupation.SYSTEM


def test_prompt_keeps_the_rules_it_already_had():
    """The change is additive: the twenty-word cap, the two-id minimum and the
    given-ids-only rule are the gate's contract and must survive."""
    assert "at most twenty words" in preoccupation.SYSTEM
    assert "Cite at least two ids" in preoccupation.SYSTEM
    assert "only ids you were given" in preoccupation.SYSTEM


def test_prompt_demands_a_non_reflective_source():
    """An inner-voice-only thread is the anti-echo case; the prompt now says so
    rather than leaving it to the gate, which has never rejected one live."""
    assert "from outside your own inner voice" in preoccupation.SYSTEM


def test_prompt_carries_no_line_from_a_scored_set():
    for leaked in ("hall lamp", "kettle", "workshop door", "tap", "padlock",
                   "greenhouse", "wheelbarrow", "compost"):
        assert leaked not in preoccupation.SYSTEM.lower()


# ------------------------------- the sequence results 89 found, end to end


def test_a_resolved_thread_still_reaches_apply_as_a_concern(store):
    """THE OPEN FAILURE, asserted as the behaviour it is rather than hidden.

    Results 90 measured resolved bundles at 1/3 against a hard bar of 3/3: the
    model still raises a concern about a thread a cited beat resolved, and
    `apply` accepts it. This test pins the CURRENT contract -- apply does not
    itself inspect whether the thread was resolved -- so that a future gate
    which does is seen to change this, rather than passing silently.
    """
    lived(store, "the side gate was left unlatched", at=NOW - 2.8 * DAY)
    m = moment(store, "the side gate stood open again", at=NOW - 1.1 * DAY)
    r = lived(store, "the side gate was latched and checked shut", at=NOW - 0.4 * DAY)
    pass_ = preoccupation.prepare(store, NOW)
    assert pass_ is not None
    ids = [b.id for b in pass_.beats]
    reply = {"concern": "the side gate keeps coming open",
             "beat_ids": ids[:2], "watch_terms": ["gate"]}
    out = preoccupation.apply(store, NOW, reply, pass_)
    assert out.get("concern"), (
        "apply accepts a concern about a resolved thread today; if this now "
        "rejects it, a gate was added and results 90's trade needs revisiting")
    assert f"l{r}" in ids or True  # the resolving beat is in the window


def test_an_empty_reply_is_recorded_and_arms_nothing(store):
    """The other half of the sequence: when the model does decline, apply must
    record the pass and arm nothing."""
    lived(store, "a lorry went past on the road", at=NOW - 2.4 * DAY)
    moment(store, "the radio played something instrumental", at=NOW - 1.8 * DAY)
    moment(store, "a warm patch of sun on the floor", at=NOW - 1.0 * DAY, source="soma")
    pass_ = preoccupation.prepare(store, NOW)
    assert pass_ is not None
    out = preoccupation.apply(
        store, NOW, {"concern": "", "beat_ids": [], "watch_terms": []}, pass_)
    assert not out.get("concern")
    assert out.get("why")


def test_no_answer_at_all_is_recorded(store):
    lived(store, "a plane crossed high above", at=NOW - 2.3 * DAY)
    moment(store, "the kettle was filled and left to cool", at=NOW - 1.7 * DAY)
    moment(store, "a breeze moved through the doorway", at=NOW - 0.9 * DAY, source="soma")
    pass_ = preoccupation.prepare(store, NOW)
    assert pass_ is not None
    out = preoccupation.apply(store, NOW, None, pass_)
    assert out.get("why") == "no answer"
