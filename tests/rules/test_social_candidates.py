"""TASK 136 D1: candidates, their pressure, and the held queue.

Fixtures from the faculties' OWN state: curiosity's candidates come from rows
written by `curiosity.add`, and rhythm's from `compare`'s own answers, so a shape
this file invents cannot pass. The pressure is route's -- the same 300 s half-life
the live loop uses -- and is asserted as such rather than re-implemented here.
"""

from __future__ import annotations

import pytest
from brain.social import moment as moment_mod
from brain.store import Store

from mind import candidates as cand
from mind import curiosity, rhythm, route

BASE_WALL = 1_760_000_000.0


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


# ------------------------------------------------------------ the wrapper


def test_a_candidate_carries_what_the_gate_needs_and_no_words():
    c = cand.Candidate(source="curiosity", target="id:Ryan", value=3.0,
                       lowest_rung=2, why="open_question")
    row = c.as_row()
    assert set(row) == {"source", "target", "value", "lowest_rung",
                        "shelf_life_s", "obligation", "why",
                        #: BRIEF 325: the motive gain already spent in `value`,
                        #: named BESIDE it so a census can tell the learned part
                        #: from the asked part. On EVERY candidate row and not
                        #: only an agenda one -- 1.0 here, which is the honest
                        #: reading for a producer that is not priced by origin
                        #: rather than a key that appears on some rows.
                        "gain"}
    assert row["gain"] == 1.0
    #: `why` IS A SLUG. The question itself is Ryan's and never reaches a
    #: `social` row -- the same rule the act and opening rows keep.
    assert row["why"] == "open_question"
    assert " " not in row["why"]


def test_a_shelf_life_past_the_QUEUES_TTL_is_refused():
    """A candidate that outlives the queue is unreachable, so the constructor
    refuses it rather than letting it sit there for ever."""
    with pytest.raises(ValueError):
        cand.Candidate(source="x", target=None, value=1.0, lowest_rung=0,
                       shelf_life_s=cand.QUEUE_TTL_S + 1.0)


def test_the_pressure_is_ROUTES_and_not_a_second_implementation():
    """Rule 126/127's numbers live in one place. Two spellings of a decay is how
    the live loop and this module come to disagree about the same quantity."""
    assert cand.PRESSURE_HALFLIFE_S is route.PRESSURE_HALFLIFE_S == 300.0
    assert cand.decay_pressure is route.decay_pressure
    assert cand.add_pressure is route.add_pressure


def test_pressure_integrates_below_threshold_and_then_DECAYS():
    """D1's own test, driven through route's own functions over a clock.

    The half-life is asserted by behaviour: one half-life halves it, and a value
    under the floor is DROPPED rather than kept as a small number -- which is what
    makes "no entry" and "a tiny entry" the same state for a reader.
    """
    pressure: dict[str, float] = {}
    for _ in range(4):
        route.add_pressure(pressure, "connection", 2.0)
    assert pressure["connection"] == pytest.approx(8.0)

    one_half_life = route.decay_pressure(pressure, 300.0, 0.0)
    assert one_half_life["connection"] == pytest.approx(4.0, abs=0.01)

    #: Far enough out that the entry falls under the 0.05 floor and is dropped.
    gone = route.decay_pressure(pressure, 3000.0, 0.0)
    assert "connection" not in gone


def test_the_pressure_cap_holds_against_a_shouting_faculty():
    pressure: dict[str, float] = {}
    for _ in range(100):
        route.add_pressure(pressure, "connection", 5.0)
    assert pressure["connection"] == pytest.approx(route.PRESSURE_CAP)


# ------------------------------------------------------- the faculties' own


def test_curiositys_candidates_come_from_ITS_OWN_open_rows(store):
    """Built by calling `curiosity.add`, so the keys, the salience and the
    open-status rule are the faculty's own rather than this test's idea of them."""
    curiosity.add(store, "what the third light does", now=1000.0)
    curiosity.add(store, "why the fan runs at night", now=1000.0)
    scene = {"people": [{"who": "id:Ryan"}]}
    got = curiosity.candidates(store, 1000.0, scene)
    assert len(got) == 2
    assert {c.source for c in got} == {"curiosity"}
    assert {c.lowest_rung for c in got} == {2}, "a question cannot be asked by a glance"
    #: ONE PERSON PRESENT: the candidate is about them.
    assert {c.target for c in got} == {"id:Ryan"}
    #: AND THE VALUES ARE SORTED, so a gate taking the head takes the loudest.
    assert [c.value for c in got] == sorted((c.value for c in got), reverse=True)


@pytest.mark.parametrize(("people", "expected"), [
    ([], None),
    ([{"who": "id:Ryan"}], "id:Ryan"),
    ([{"who": "id:Ryan"}, {"who": "anon:4f"}], None),
])
def test_the_target_is_a_person_ONLY_when_there_is_exactly_one(store, people, expected):
    """A question is about the world and becomes about a person only when there is
    one person to ask. With two, picking the first roster key would be an invented
    join -- the fault task 112 paid for eleven times."""
    curiosity.add(store, "what the third light does", now=1000.0)
    got = curiosity.candidates(store, 1000.0, {"people": people})
    assert got[0].target == expected


def test_rhythms_candidates_wrap_COMPARES_answers_and_add_nothing():
    """`compare` decides what a deviation IS, including rule 155's "an unknown
    present is not a deviation, it is an absence of evidence" -- so an unknown
    presence yields no candidate, without this module having an opinion."""
    observed = rhythm.Observed(present=None, music_recent=False, heard_30m=0)
    expected = {"n": 50, "presence_p": 0.9, "music_n": 50, "music_p": 0.1}
    assert rhythm.compare(expected, observed) == []
    assert rhythm.candidates(expected, observed, 1000.0) == []

    seen = rhythm.Observed(present=False, music_recent=False, heard_30m=0)
    deviations = rhythm.compare(expected, seen)
    got = rhythm.candidates(expected, seen, 1000.0)
    assert len(got) == len(deviations)
    if got:
        assert {c.lowest_rung for c in got} == {3}, "rhythm expresses, it does not ask"
        assert {c.source for c in got} == {"rhythm"}
        #: THE PROSE STAYS BEHIND: `Deviation.text` is for the inner voice.
        for candidate, deviation in zip(got, deviations, strict=True):
            assert candidate.why == deviation.kind
            assert candidate.why != deviation.text


# ------------------------------------------------------- the held queue


def test_the_queue_keeps_every_held_want_oldest_first(store):
    """BRIEF 590 (was `test_the_queue_caps_at_five_and_drops_the_OLDEST`): no
    count cuts the queue; seven distinct wants held are seven flushed, oldest
    first. The TTL removes the stale."""
    now = [1000.0]
    m = moment_mod.Moment(store, clock=lambda: now[0],
                          wall=lambda: BASE_WALL + now[0] - 1000.0)
    for i in range(7):
        now[0] += 1.0
        m.hold_candidate(cand.Candidate(source="curiosity", target=None,
                                        value=float(i), lowest_rung=2,
                                        why=f"q{i}"))
    held = m.flush_held()
    assert [e["why"] for e in held] == [f"q{i}" for i in range(7)]


def test_an_OBLIGATION_bypasses_the_queue(store):
    """An obligation is something the robot said it would do; holding one behind
    four curiosities until an opening is how a promise quietly becomes a lie."""
    now = [1000.0]
    m = moment_mod.Moment(store, clock=lambda: now[0],
                          wall=lambda: BASE_WALL)
    held = m.hold_candidate(cand.Candidate(source="rituals", target="id:Ryan",
                                           value=9.0, lowest_rung=2,
                                           why="promised", obligation=True))
    assert held is False
    assert m.flush_held() == [], "an obligation was queued"


def test_the_queue_EXPIRES_at_its_TTL_and_a_flush_empties_it(store):
    now = [1000.0]
    m = moment_mod.Moment(store, clock=lambda: now[0],
                          wall=lambda: BASE_WALL + now[0] - 1000.0)
    m.hold_candidate(cand.Candidate(source="curiosity", target=None, value=1.0,
                                    lowest_rung=2, why="q"))
    now[0] += cand.QUEUE_TTL_S - 1.0
    assert len(m.flush_held()) == 1, "dropped before its TTL"

    m.hold_candidate(cand.Candidate(source="curiosity", target=None, value=1.0,
                                    lowest_rung=2, why="q2"))
    now[0] += cand.QUEUE_TTL_S + 1.0
    assert m.flush_held() == [], "a stale candidate survived its TTL"


def test_a_flush_TAKES_the_queue_so_an_opening_cannot_act_twice(store):
    """The `_audio_run_id` rule in D1's field: a flush that left the queue in
    place would offer the same candidates at the next opening too, and the gates
    are re-checked per flush precisely because what passed then may not pass now."""
    now = [1000.0]
    m = moment_mod.Moment(store, clock=lambda: now[0], wall=lambda: BASE_WALL)
    m.hold_candidate(cand.Candidate(source="curiosity", target=None, value=1.0,
                                    lowest_rung=2, why="q"))
    assert len(m.flush_held()) == 1
    assert m.flush_held() == [], "the queue was read rather than taken"


def test_the_held_queue_rides_the_moment_row_and_survives_a_restart(store):
    now = [1000.0]
    m = moment_mod.Moment(store, clock=lambda: now[0],
                          wall=lambda: BASE_WALL + now[0] - 1000.0)
    m.hold_candidate(cand.Candidate(source="curiosity", target=None, value=2.0,
                                    lowest_rung=2, why="q"))
    m.tick(present=[])
    row = store.get("state", "social.moment")["json"]
    assert [e["why"] for e in row["held"]] == ["q"]

    second = moment_mod.Moment(store, clock=lambda: now[0],
                               wall=lambda: BASE_WALL + now[0] - 1000.0)
    assert second.loaded is True
    assert [e["why"] for e in second.flush_held()] == ["q"]


# ------------------------------- the held row's agenda join (2026-10-13) -----


def test_THE_HELD_ROW_CARRIES_AN_OPAQUE_REF_AND_NO_WORD_OF_THE_SUBJECT():
    """The ruled allowlist, driven with a `meta` full of text.

    **THE FLIPPING ASSERTION IS FIRST.** gx10-1's reading, 2026-10-13: a pin is
    only a tripwire if the assertion that flips is the first one that can fail --
    its brief-159 xfail asserted pre-fix behaviour BEFORE the line it was named
    for, so with the fix landed it would have gone on reporting XFAIL and nobody
    would have learned. So the subject's absence is asserted before anything
    else here: if a later edit starts persisting `meta` whole, THIS line is what
    reds, not a key-set comparison three lines down.
    """
    ident = "curiosity:id:Ryan:the dripping kitchen tap he mentioned"
    c = cand.Candidate(source="agenda", target="id:Ryan", value=40.0, lowest_rung=4,
                  why="curiosity",
                  meta={"agenda_id": ident, "subject": "the dripping kitchen tap",
                        "origin": "curiosity", "note": "he sounded annoyed"})
    row = c.as_row()

    #: FIRST, and deliberately: not one word of any text field is in the row.
    for word in ("dripping", "kitchen", "tap", "annoyed", "mentioned"):
        assert word not in str(row), word
    assert "subject" not in row and "note" not in row and "origin" not in row
    assert "agenda_id" not in row, "the IDENT itself is the thing that must not land"

    #: And the one identifier that does: fixed-length hex, no content.
    assert row["agenda_ref"] == cand.ref_for(ident)
    assert len(row["agenda_ref"]) == cand.REF_CHARS
    assert all(ch in "0123456789abcdef" for ch in row["agenda_ref"])
    #: The roster key was ALREADY here and needed no decision.
    assert row["target"] == "id:Ryan"


def test_A_CANDIDATE_WITH_NO_AGENDA_ID_ADDS_NO_REF():
    """A curiosity or rhythm candidate has no ident, so the key is absent."""
    c = cand.Candidate(source="curiosity", target=None, value=1.0, lowest_rung=2)
    assert "agenda_ref" not in c.as_row()
    assert cand.ref_for(None) == "" and cand.ref_for("") == "" and cand.ref_for(7) == ""


def test_THE_REF_ROUND_TRIPS_THROUGH_THE_QUEUE_AND_RESOLVES_TO_THE_REAL_ID():
    ident = "curiosity:id:Ryan:the dripping kitchen tap he mentioned"
    c = cand.Candidate(source="agenda", target="id:Ryan", value=40.0, lowest_rung=4,
                  why="curiosity", meta={"agenda_id": ident, "subject": "x"})
    back = cand.from_row(cand.hold([], c, now=100.0)[0])
    assert back is not None
    assert back.meta == {"agenda_ref": cand.ref_for(ident)}, "only the ref survives"

    rows = [{"id": ident, "subject": "the dripping kitchen tap",
             "origin": "curiosity"}, {"id": "rhythm:-:a hum"}]
    got = cand.resolve_refs([back], rows)
    assert got[0].meta["agenda_id"] == ident
    #: ALL THREE come back, and from the AGENDA's rows rather than the held row:
    #: restoring the id alone would leave 158's D3 reading `unknown` for the two
    #: fields its state is about, which is the defect and not a fix of it.
    assert got[0].meta["subject"] == "the dripping kitchen tap"
    assert got[0].meta["origin"] == "curiosity"
    #: The ref stays beside them, so a reader of the resolved candidate can tell
    #: a restored join from one that was never held.
    assert got[0].meta["agenda_ref"] == cand.ref_for(ident)


def test_AN_UNRESOLVABLE_REF_LEAVES_THE_CANDIDATE_OFFERABLE_AND_UNNAMED():
    """An item swept while its candidate waited. The honest answer is `unknown`.

    Not an error and not a drop: the want is still offered, and 158's D3 reads
    `unknown` for a subject nobody can name any more rather than being handed
    one that is not its own.
    """
    ident = "curiosity:id:Ryan:the tap"
    c = cand.Candidate(source="agenda", target="id:Ryan", value=40.0, lowest_rung=4,
                  why="curiosity", meta={"agenda_id": ident})
    back = cand.from_row(cand.hold([], c, now=100.0)[0])
    got = cand.resolve_refs([back], [{"id": "rhythm:-:something else"}])
    assert len(got) == 1, "still offerable"
    assert "agenda_id" not in got[0].meta
    assert got[0].meta == {"agenda_ref": cand.ref_for(ident)}


def test_AN_AMBIGUOUS_REF_RESOLVES_TO_NOTHING_RATHER_THAN_GUESSING():
    """Driven by a DUPLICATE id, which is the only way to reach the branch.

    The condition it exists for is a sha256 collision between two DIFFERENT
    idents, which is not constructible here, so what is driven is the poisoning
    path and not a real collision -- said plainly rather than implied, because a
    guard whose true condition cannot be produced is tested for its mechanism
    only. `agenda.add` upserts by id, so a duplicate cannot arise in production
    either: this branch is unreachable today and exists so that the failure mode
    of a collision is a MISSED join and never a want raised under another want's
    subject.
    """
    ident = "curiosity:id:Ryan:the tap"
    c = cand.Candidate(source="agenda", target="id:Ryan", value=40.0, lowest_rung=4,
                  why="curiosity", meta={"agenda_id": ident})
    back = cand.from_row(cand.hold([], c, now=100.0)[0])
    rows = [{"id": ident, "subject": "a"}, {"id": ident, "subject": "b"}]
    got = cand.resolve_refs([back], rows)
    assert "agenda_id" not in got[0].meta, "a poisoned ref must not resolve"
    assert "subject" not in got[0].meta, "and no subject is guessed either"
    #: And the order cannot matter: the second sighting poisons whichever came
    #: first, so a reversed list gives the same refusal.
    assert "agenda_id" not in cand.resolve_refs([back], rows[::-1])[0].meta
