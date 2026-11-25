"""The loop residents this slice owns, and what the five faculties share.

BRIEF 625: a decay pass that ages a row is one where he could be asked
(`could_ask=True`); held time is `test_625`'s.

`docs/rules/mind-inner-voice.md` s1.2 (rest beats, the curiosity decay commit,
the two drains) and `mind-faculties.md` s3 and s11 (the shared vocabulary and
the three curiosity budgets). Everything here is model-free and every `now` is
a number the test chooses.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store

from mind import residents

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()
DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def moment(store, text, *, at=NOW, source="felt_unnamed"):
    return residents.admit_moment(store, text, now=at, source=source)


def lived(store, text, *, at=NOW):
    from mind.common import iso

    return store.append(
        "ledger",
        {
            "source": residents.MEMORY_SOURCE,
            "json": {
                "event": residents.LIVED_EVENT,
                "family": residents.MEMORY_FAMILY,
                "text": text,
                "at": iso(at),
                "source": "lived",
            },
        },
        writer="test",
    )


def curiosity(store, key, **payload):
    store.set("state", key, {"json": payload}, writer="test")


# --------------------------------------------------------------- constants


def test_constants_carry_verbatim():
    """s3 `REFLECTIVE_SOURCES`; s11's three budgets and decays; `IV:515-519`."""
    #: TASK 183: this module no longer DEFINES the firewall, it reads it, so
    #: the assertion here is about the IMPORT GRAPH and not about the set --
    #: restating the members would be the second literal copy 183 removed.
    #: The membership is asserted once, in
    #: `tests/rules/test_reflective_sources_owner.py`, in the architecture's
    #: words.
    from mind import common

    assert residents.REFLECTIVE_SOURCES is common.REFLECTIVE_SOURCES
    assert residents.INNER_LIFE_SOURCES is common.INNER_LIFE_SOURCES
    assert "lived" not in residents.REFLECTIVE_SOURCES, "`lived.py:20-22`: never added"
    assert (residents.ACTIVE_CAP, residents.REFLECTIVE_CAP, residents.EPHEMERAL_CAP) == (8, 10, 10)
    #: TASK 310 step 8 / decision 120, Ryan 2026-10-29: "10 days for
    #: curiosities is too long, let's half that to 5 days". The decay this
    #: buys is pinned beside the constant in
    #: `test_310_a_topic_he_does_not_answer_cools_off.py`.
    assert residents.SALIENCE_HALFLIFE_D == 5.0
    assert residents.EPHEMERAL_HALFLIFE_S == 2700.0
    assert residents.EPHEMERAL_ABANDON_S == 10800.0
    assert residents.EPHEMERAL_PROMOTE_SPIKES == 2
    assert residents.DURABLE_ABANDON_S == 30 * 86400.0
    assert residents.ARM_SALIENCE == 0.5
    assert residents.DECAY_EVERY_S == 300.0
    assert (residents.VOICED_WAIT_S, residents.VOICED_GIVEUP_S) == (20.0, 2400.0)
    assert residents.PENDING_CAP == 24
    assert residents.SIG_TERMS == 12


# -------------------------------------------------------------- substrate


def test_substrate_is_moments_and_lived_beats_in_time_order():
    """`inner_voice.py:582-611`: "recent moments plus lived beats"."""
    with Store.open(":memory:") as store:
        b = moment(store, "the light changed", at=NOW - 60)
        a = lived(store, "Ryan said he'd water the plants", at=NOW - 120)
        beats = residents.substrate(store, NOW, moments_s=DAY, lived_s=DAY)
    assert [x.id for x in beats] == [f"l{a}", f"m{b}"]
    assert [x.kind for x in beats] == ["lived", "moment"]


WINDOW_CASES = [
    ("a moment inside its window is in", "moment", 3600.0, True),
    ("a moment outside its window is out", "moment", 4 * DAY, False),
    ("a lived beat inside its window is in", "lived", 3600.0, True),
    ("a lived beat outside its window is out", "lived", 6 * DAY, False),
]


@pytest.mark.parametrize("name,kind,age,expected", WINDOW_CASES, ids=[c[0] for c in WINDOW_CASES])
def test_substrate_windows(name, kind, age, expected):
    """s10.3's windows: three days of moments, five days of lived beats."""
    with Store.open(":memory:") as store:
        if kind == "moment":
            moment(store, "x", at=NOW - age)
        else:
            lived(store, "x", at=NOW - age)
        beats = residents.substrate(store, NOW, moments_s=3 * DAY, lived_s=5 * DAY)
    assert bool(beats) is expected


# --------------------------------------------------------------- grounding


def test_a_fabricated_anchor_never_resolves(store):
    """`inner_voice.py:616-667`: "a glib analogy armed on a fabricated id can
    never reach behavior"."""
    moment(store, "the kettle again")
    assert residents.resolve(store, "m9999") is None
    assert residents.resolve(store, "nonsense") is None
    assert residents.resolve(store, "") is None


def test_the_kind_letter_must_match(store):
    """A moment cited as a lived beat does not resolve: the id is the anchor,
    not a number that happens to exist."""
    row = moment(store, "the kettle again")
    assert residents.resolve(store, f"m{row}") is not None
    assert residents.resolve(store, f"l{row}") is None


GROUNDING_CASES = [
    ("a resolving id and a tracing term is grounded", True, ["kettle"], True),
    ("a resolving id with no tracing term is not", True, ["submarine"], False),
    ("a tracing term with no resolving id is not", False, ["kettle"], False),
    ("no terms at all is not", True, [], False),
]


@pytest.mark.parametrize(
    "name,real,terms,expected", GROUNDING_CASES, ids=[c[0] for c in GROUNDING_CASES]
)
def test_grounding_needs_both_halves(store, name, real, terms, expected):
    """`inner_voice.py:616-667`: the ids must resolve AND >=1 watch term must
    trace to a real beat's text."""
    row = moment(store, "the kettle boiled twice before he came back")
    ids = [f"m{row}"] if real else ["m4242"]
    beats, why = residents.grounded(store, ids, terms)
    assert bool(beats) is expected
    assert (why == "") is expected


# ------------------------------------------------------- curiosity decay


def test_durable_decay_composes_exactly(store):
    """`curiosity.py:35,41,538-567`: "repeated commits compose EXACTLY, no
    double-counting" -- the half-life over one commit or two.

    **THE HORIZON IS THE HALF-LIFE AND THE EXPECTATION IS 0.5** (task 310 step
    8). This read `NOW + 5 * DAY` and `NOW + 10 * DAY` against a ten-day
    half-life, so the two literals were the constant written twice more; when
    Ryan halved it to five (decision 120) the composition this test exists for
    was unchanged and the test still went red. The horizon is now derived --
    `t = half-life` is the DEFINITION of a half-life, not an expectation routed
    through the code under test -- and the number asserted, 0.5, is the one
    that cannot move with it. The intermediate commit stays at half the horizon
    so there are still two commits to compose.
    """
    half = residents.SALIENCE_HALFLIFE_D * DAY
    curiosity(store, "curiosity.a", question="a", salience=1.0, last_decay_ts=NOW,
              last_touched_ts=NOW)
    curiosity(store, "curiosity.b", question="b", salience=1.0, last_decay_ts=NOW,
              last_touched_ts=NOW)
    residents.decay_curiosities(store, NOW + half / 2.0, could_ask=True)
    residents.decay_curiosities(store, NOW + half, could_ask=True)
    once = store.get("state", "curiosity.b")["json"]["salience"]
    curiosity(store, "curiosity.c", question="c", salience=1.0, last_decay_ts=NOW,
              last_touched_ts=NOW)
    residents.decay_curiosities(store, NOW + half, could_ask=True)
    twice = store.get("state", "curiosity.c")["json"]["salience"]
    assert once == pytest.approx(0.5, abs=1e-6)
    assert once == pytest.approx(twice, abs=1e-9)


def test_ephemeral_decays_on_its_own_half_life(store):
    """`curiosity.py:42-46`: 2,700 s, not the durable half-life."""
    curiosity(store, "curiosity.e", question="e", salience=0.95, ephemeral=True,
              last_decay_ts=NOW, last_touched_ts=NOW)
    residents.decay_curiosities(store, NOW + 2700.0, could_ask=True)
    assert store.get("state", "curiosity.e")["json"]["salience"] == pytest.approx(0.475, abs=1e-6)


ABANDON_CASES = [
    ("an ephemeral untouched three hours is abandoned", True, 10800.0, "archived"),
    ("an ephemeral untouched an hour is not", True, 3600.0, "open"),
    ("a durable untouched thirty days is abandoned", False, 30 * DAY, "archived"),
    ("a durable untouched twenty days is not", False, 20 * DAY, "open"),
]


@pytest.mark.parametrize(
    "name,ephemeral,age,status", ABANDON_CASES, ids=[c[0] for c in ABANDON_CASES]
)
def test_staleness_abandons(store, name, ephemeral, age, status):
    """`curiosity.py:36,569-574`: the two staleness rules."""
    curiosity(store, "curiosity.x", question="x", salience=0.9, ephemeral=ephemeral,
              status="open", last_decay_ts=NOW, last_touched_ts=NOW)
    residents.decay_curiosities(store, NOW + age, could_ask=True)
    assert store.get("state", "curiosity.x")["json"]["status"] == status


def test_no_budget_archives_by_count(store):
    """`curiosity.py:34,47-59,576-591` was reflective 10, ephemeral 10, "each
    sorted by salience, overflow abandoned". BRIEF 568: the durable class has
    no archive cap; BRIEF 590 (was `test_the_three_budgets_are_separate`):
    nor has any other, so all twelve of each class stay open."""
    for i in range(12):
        curiosity(store, f"curiosity.d{i}", question=f"d{i}", salience=0.9 - i * 0.01,
                  last_decay_ts=NOW, last_touched_ts=NOW)
    for i in range(12):
        curiosity(store, f"curiosity.loom-{i}", question=f"l{i}", salience=0.9 - i * 0.01,
                  last_decay_ts=NOW, last_touched_ts=NOW)
    for i in range(12):
        curiosity(store, f"curiosity.e{i}", question=f"e{i}", salience=0.9 - i * 0.01,
                  ephemeral=True, last_decay_ts=NOW, last_touched_ts=NOW)
    residents.decay_curiosities(store, NOW + 1.0)
    open_rows = [
        (k, r) for k, r in residents.read_curiosities(store) if r.get("status") != "archived"
    ]
    #: 295: `is_arm` takes the ROW. These rows are seeded directly and carry
    #: no `kind`, so they ride the dated prefix fallback -- which is exactly
    #: the population the fallback exists for, and the reading is the same.
    durable = [k for k, r in open_rows
               if not r.get("ephemeral") and not residents.is_arm(k, r)]
    arms = [k for k, r in open_rows if not r.get("ephemeral") and residents.is_arm(k, r)]
    ephemeral = [k for k, r in open_rows if r.get("ephemeral")]
    assert (len(durable), len(arms), len(ephemeral)) == (12, 12, 12)


def test_an_expired_arm_is_dropped(store):
    """The preoccupation arm's TTL (`inner_voice.py:809-834`): 172,800 s."""
    from mind.common import iso

    curiosity(store, "curiosity.preoccupation-po-1", question="p", salience=0.5,
              last_decay_ts=NOW, last_touched_ts=NOW, expires_at=iso(NOW + 10.0))
    residents.decay_curiosities(store, NOW + 11.0)
    assert store.get("state", "curiosity.preoccupation-po-1")["json"]["status"] == "archived"


# ------------------------------------------------------------ rest beats


REST_CASES = [
    ("the first sight of the row is not a flip", None, True, None),
    ("awake to dozing is a beat", False, True, residents.DOZE_TEXT),
    ("dozing to awake is a beat", True, False, residents.WAKE_TEXT),
    ("no change is no beat", True, True, None),
]


@pytest.mark.parametrize(
    "name,was,resting,text", REST_CASES, ids=[c[0] for c in REST_CASES]
)
def test_rest_beats(store, name, was, resting, text):
    """`IV:2512-2545`: a moment on the `resting` flip, and only on the flip."""
    if was is not None:
        store.set("state", "rest", {"json": {"resting": was}}, writer="test")
        residents.rest_beats(store, NOW - 1)
    store.set("state", "rest", {"json": {"resting": resting}}, writer="test")
    out = residents.rest_beats(store, NOW)
    if text is None:
        assert out.get("beat") is None
    else:
        row = store.query("ledger", where={"source": "memory"}, order="id desc", limit=1)[0]
        assert row["json"]["source"] == "rest"
        assert row["json"]["moment"] == text


def test_no_rest_row_is_not_a_beat(store):
    assert residents.rest_beats(store, NOW)["skipped"] == "no rest row"


# ------------------------------------------- the refractory and its phase


PHASE_CASES = [
    # (faculty, refractory, offset, due at +0, due at +599, due at +600)
    ("loom", 900.0, 0.0, True, True, True),
    ("replay", 600.0, 150.0, False, True, True),
    ("reverie", 1500.0, 300.0, False, True, True),
    ("preoccupation", 1800.0, 450.0, False, True, True),
    ("belief", 900.0, 600.0, False, False, True),
]


@pytest.mark.parametrize(
    "faculty,refractory,offset,at0,at599,at600",
    PHASE_CASES,
    ids=[c[0] for c in PHASE_CASES],
)
def test_the_phase_offsets_stagger_the_first_fire(
    store, faculty, refractory, offset, at0, at599, at600
):
    """`IV:691-707`: the first-fire phase offset, so "equal cadences don't
    align and stampede the 35B after a restart".

    `seed` stamps every unseen faculty at `now - refractory + offset` once, at
    attach, so the phases are measured from ONE instant. Loom (offset 0) and
    belief (offset 600) share a 900 s refractory and would otherwise fire on
    the same tick forever.
    """
    residents.seed(store, {faculty: (refractory, offset)}, NOW)
    state = residents.load_reflective(store)
    kw = {"refractory_s": refractory, "offset_s": offset}
    assert residents.due(state, faculty, NOW, **kw)[0] is at0
    assert residents.due(state, faculty, NOW + 599, **kw)[0] is at599
    assert residents.due(state, faculty, NOW + 600, **kw)[0] is at600


def test_the_stamp_is_what_survives_a_restart(store):
    """`IV:2570-2573`: "the pass state keys are persisted across restarts"."""
    residents.seed(store, {"loom": (900.0, 0.0)}, NOW)
    residents.stamp(store, "loom", NOW)
    state = residents.load_reflective(store)
    assert residents.due(state, "loom", NOW + 899, refractory_s=900, offset_s=0)[0] is False
    assert residents.due(state, "loom", NOW + 900, refractory_s=900, offset_s=0)[0] is True


def test_seed_leaves_an_existing_stamp_alone(store):
    residents.stamp(store, "loom", NOW - 10)
    residents.seed(store, {"loom": (900.0, 0.0)}, NOW)
    assert residents.load_reflective(store)["last_loom_at"] == NOW - 10


# ------------------------------- TASK 100 Part E: the attempt and the error


def test_a_stamp_without_an_error_clears_the_one_before_it(store):
    """**E.2.1.** `stamp()` set only the keys it was handed, so a
    `<faculty>_error` written by the failure path was never cleared by
    anything: after the next good pass the store carried a fresh
    `last_loom_at` beside a stale error string, with no way to date it.

    The clearing is here, at the writer, rather than an `error=None` passed
    from each success path, because there are six writers of a clean stamp
    against one of the error -- a rule at the caller is one the next caller
    forgets. The key is DROPPED rather than set to `None` so that "absent" and
    "failed with no message" stay different readings.

    Seen to fail: with `_write_extras`'s `state.pop(...)` line removed,
    `loom_error` survived the clean stamp.
    """
    residents.stamp(store, "loom", NOW, error="tier b is not answering")
    assert residents.load_reflective(store)["loom_error"] == "tier b is not answering"
    residents.stamp(store, "loom", NOW + 900)
    state = residents.load_reflective(store)
    assert "loom_error" not in state, state
    assert state["last_loom_at"] == NOW + 900
    # An extra that is NOT the error is untouched by the rule: only the error
    # key is the sticky one, because only it makes a claim about the last pass.
    residents.stamp(store, "loom", NOW, note="kept")
    residents.stamp(store, "loom", NOW + 900)
    assert residents.load_reflective(store)["loom_note"] == "kept"


def test_an_attempt_is_stamped_apart_from_a_pass(store):
    """**E.3.** A fire that reached the tier and got nothing did not happen,
    exactly as a held fire did not happen, so it must not advance the
    refractory. It is still recorded, because "the last thing this faculty did
    was fail" is what `ReflectiveJobs._rearm` reads to come back at the retry
    interval instead of at the 1 s floor (task 18 finding F4).

    Seen to fail: with `stamp_attempt` writing `run_key(name)` instead of
    `attempt_key(name)`, `last_loom_at` moved and `due` reported the faculty
    not ready for a full refractory after a failure.
    """
    residents.stamp(store, "loom", NOW - 900)
    residents.stamp_attempt(store, "loom", NOW, error="tier b is not answering")
    state = residents.load_reflective(store)
    assert state["last_loom_at"] == NOW - 900, "the refractory stamp did not move"
    assert state["last_loom_attempt_at"] == NOW
    assert state["loom_error"] == "tier b is not answering"
    assert residents.due(state, "loom", NOW, refractory_s=900, offset_s=0)[0] is True


def test_last_attempt_answers_only_while_the_failure_is_the_latest_thing(store):
    """`last_attempt` compares the two stamps rather than looking at the error
    text, which the next clean stamp clears: a comparison of two times is a
    quantity, a present-or-absent string is a label.

    Seen to fail: with the `last >= at` comparison dropped, `last_attempt`
    went on reporting the failure after the faculty had recovered, and every
    later re-arm came back at the retry interval instead of the refractory.
    """
    assert residents.last_attempt(residents.load_reflective(store), "loom") is None
    residents.stamp_attempt(store, "loom", NOW, error="gone")
    assert residents.last_attempt(residents.load_reflective(store), "loom") == NOW
    residents.stamp(store, "loom", NOW + 300)
    assert residents.last_attempt(residents.load_reflective(store), "loom") is None
    # And a failure AFTER that pass is the latest thing again.
    residents.stamp_attempt(store, "loom", NOW + 1200, error="gone again")
    assert residents.last_attempt(residents.load_reflective(store), "loom") == NOW + 1200


def test_the_three_key_names_are_built_in_one_place(store):
    """A reader and a writer share the key as one constant, never as two
    strings (CLAUDE.md, `pcm_sec` against `pcm_seconds`). `due`, `seed`,
    `stamp`, `stamp_attempt` and `last_attempt` all go through these three.
    """
    assert residents.run_key("loom") == "last_loom_at"
    assert residents.attempt_key("loom") == "last_loom_attempt_at"
    assert residents.error_key("loom") == "loom_error"
    residents.stamp_attempt(store, "loom", NOW, error="e")
    state = residents.load_reflective(store)
    for key in (residents.attempt_key("loom"), residents.error_key("loom")):
        assert key in state, (key, state)


# ------------------------------------------------------ the writeback drain


def pending(store, *, faculty="loom", run_id="r1", at=NOW, text="a thread closed"):
    return residents.record_reflective_fire(
        store, now=at, faculty=faculty, arm_id="loom-1", run_id=run_id, text=text
    )


DRAIN_CASES = [
    ("under the 20 s wait it is left alone", 10.0, True, "waiting", 0),
    ("voiced folds back as a moment", 30.0, True, "written", 1),
    ("not voiced is dropped without a moment", 30.0, False, "dropped", 0),
    ("unresolved stays pending", 30.0, None, "pending", 0),
    ("past the give-up it is dropped", 2400.0, True, "dropped", 0),
]


@pytest.mark.parametrize(
    "name,age,answer,counter,moments", DRAIN_CASES, ids=[c[0] for c in DRAIN_CASES]
)
def test_the_writeback_drain(store, name, age, answer, counter, moments):
    """`IV:515-526`: "only a realization FAST actually voiced ... folds back as
    a moment with the faculty's source" -- "no confab-laundering"."""
    pending(store)
    out = residents.writeback_drain(
        store, NOW + age, voiced=lambda _s, _r: answer
    )
    assert out[counter] == 1
    rows = [
        r for r in store.query("ledger", where={"source": "memory"}, limit=50)
        if r["json"].get("event") == "mark_moment"
    ]
    assert len(rows) == moments
    if moments:
        assert rows[0]["json"]["source"] == "loom"


def test_the_drain_honours_the_writeback_knob(store):
    """`IV:515-525`: the drain rides `iv_loom_writeback` / `iv_reverie_writeback`."""
    pending(store)
    out = residents.writeback_drain(
        store, NOW + 30, voiced=lambda _s, _r: True, enabled={"loom": False}
    )
    assert out["off"] == 1 and out["written"] == 0


def test_the_pending_ledger_is_capped_at_24(store):
    """`IV:519`: pending cap 24."""
    for i in range(30):
        pending(store, run_id=f"r{i}", at=NOW + i)
    state = residents.load_reflective(store)  # not this row
    del state
    from mind.common import read_state

    rows = read_state(store, residents.WRITEBACK_STATE)["pending"]
    assert len(rows) == 24
    assert rows[0]["run_id"] == "r6", "the oldest fall off, not the newest"


def test_the_resolver_still_waits_when_no_turn_names_the_proposal(store):
    """The exact-identity gate: "an EXACT match -- NOT a timing/supersede
    heuristic" (`IV:938-948`).

    With no delivering turn naming this proposal the store cannot tell "not yet"
    from "never", so the entry waits for its give-up rather than being guessed
    either way. Migration 0010 gave `turns` the column; an empty answer is still
    an honest one.
    """
    pending(store)
    assert residents.voiced_by_run(store, "r1") is None
    out = residents.writeback_drain(store, NOW + 30)
    assert out["pending"] == 1 and out["written"] == 0


def _delivering_turn(store, run_id: str, outcome: str | None):
    """An assistant turn that spoke proposal `run_id`, with an audio outcome."""
    turn_id = store.append(
        "turns",
        {"session_id": "reachy", "role": "assistant", "text": "said it out loud",
         "run_id": f"delivery-of-{run_id}", "source_proposal_run": run_id},
        writer="brain.turn",
    )
    if outcome is not None:
        store.set_speech_outcome(turn_id, outcome=outcome, writer="test")
    return turn_id


@pytest.mark.parametrize(
    ("outcome", "voiced", "why"),
    [
        ("spoken", True, "the whole reply was heard"),
        ("cut", True, "some of it was heard, so it was voiced"),
        ("cancelled", False, "nobody heard any of it"),
        ("silent", False, "there was no audio at all"),
        (None, None, "the mark has not landed yet; the store cannot say"),
    ],
)
def test_the_resolver_reads_the_delivering_turns_speech_outcome(store, outcome, voiced, why):
    """[task 20 B.5] the gate is `source_proposal_run` + `speech_outcome`.

    Part A's column is what "spoken" means now, which is why B.5 needed no
    second one: the drain asks "which proposal was this" and "was it heard",
    and 0010 plus 0009 answer exactly those two.

    The NULL row is rewritten, not deleted, and this is why. Task 20 B.5 read
    NULL as `True` -- "a text-only delivery: the turn exists, so it was
    delivered" -- and task 21 B.3 measured what that costs on a live box: the
    drain fires at `VOICED_WAIT_S` = 20 s, and at 20 s the outcome of any reply
    longer than twenty seconds is still NULL because the robot is still
    speaking it. So for exactly the long replies a realization rides on, the
    gate answered "was it delivered", not "was it heard". Task 23 Part B makes
    NULL `None`: the store cannot say yet, and the drain waits for the mark
    rather than crediting it. What happens when it never lands is the horizon,
    tested below.
    """
    _delivering_turn(store, "r1", outcome)
    assert residents.voiced_by_run(store, "r1") is voiced, why


def test_the_drain_folds_a_voiced_realization_back_end_to_end(store):
    """[task 20 B.5] the whole path: a pending realization, a delivering turn
    that spoke it, and a moment in the ledger.

    This is what task 18 built and could not finish -- it recorded the drain as
    waiting on a column that did not exist. With 0010 the entry resolves on the
    first drain after the delivery instead of expiring at 2,400 s.
    """
    pending(store)
    _delivering_turn(store, "r1", "spoken")

    out = residents.writeback_drain(store, NOW + 30)
    assert out["written"] == 1, out
    assert out["pending"] == 0

    moments = [
        row for row in store.query("ledger", where={"source": "memory"}, order="id desc", limit=20)
        if (row.get("json") or {}).get("event") == "mark_moment"
    ]
    assert moments, "a voiced realization folds back as a moment"


def test_a_realization_nobody_heard_is_not_folded_back(store):
    """The point of the gate. A proposal whose delivery was cancelled before any
    audio was never voiced, and must not become a memory of having said it."""
    pending(store)
    _delivering_turn(store, "r1", "cancelled")
    out = residents.writeback_drain(store, NOW + 30)
    assert out["written"] == 0


def test_a_voiced_preoccupation_cools_its_concern(store):
    """s10.3: "a verified voiced ask halves the decayed strength and
    re-baselines `last`" -- "said out loud, it weighs less"."""
    from mind.common import write_state

    from mind import preoccupation

    write_state(
        store,
        preoccupation.STATE,
        {"concerns": [{"id": "po-1", "concern": "c", "strength": 1.0, "last": NOW,
                       "beat_ids": ["m1"]}]},
        writer="test",
    )
    residents.record_reflective_fire(
        store, now=NOW, faculty="preoccupation", arm_id="preoccupation-po-1",
        run_id="r9", text="c",
    )
    residents.writeback_drain(
        store, NOW + 30, voiced=lambda _s, _r: True,
        on_voiced=preoccupation.cool_from_writeback,
    )
    assert preoccupation.load(store)["concerns"][0]["strength"] == pytest.approx(0.5, abs=1e-3)


# ------------------------------------------------------------- signature


SIG_CASES = [
    ("stopwords are dropped", "because that would have been", ()),
    ("short words are dropped", "one two the cat sat", ()),
    ("stems collapse", "reaching reached reaches", ("reach",)),
]


@pytest.mark.parametrize("name,text,expected", SIG_CASES, ids=[c[0] for c in SIG_CASES])
def test_signature(name, text, expected):
    """`replay.py:33,58-76`: ">=4-char non-stopword words, sorted, first 12",
    "recurrence is detectable without embeddings"."""
    assert residents.signature(text) == expected


def test_signature_is_capped_at_twelve():
    text = " ".join("word" + chr(ord("a") + i) * 3 for i in range(20))
    assert len(residents.signature(text)) == 12


def test_jaccard():
    assert residents.jaccard(("a", "b"), ("a", "b")) == 1.0
    assert residents.jaccard(("a", "b"), ("b", "c")) == pytest.approx(1 / 3)
    assert residents.jaccard((), ("a",)) == 0.0


# ------------------------------------ task 23 Part B: the outcome horizon
#
# Results 21 B.3: "the gate is in practice 'was it delivered', not 'was it
# heard'". The gate now defers on a NULL `speech_outcome` and the drain gives
# that deferral its own, much shorter horizon, measured from the delivering
# turn rather than from the pending entry. These are the four states that
# horizon can be in.


def _delivered(at: float):
    """A `delivered_at` gate that says the delivery started at `at`.

    Injected rather than written into `turns`, for the reason `voiced=` is
    injected two hundred lines up: the store stamps `ts` with the real clock and
    these tests run on a fixed one, so a real row could only be tested with a
    tolerance. `test_the_delivered_at_reader_reads_a_real_turn` covers the
    default reader against a real row.
    """
    return lambda _s, _r: at


def test_a_delivered_reply_whose_mark_has_not_landed_is_held(store):
    """Under the horizon the entry waits. This is the case task 21 B.3 hit
    live: the drain fired at +21 s and the robot was still speaking."""
    pending(store)
    out = residents.writeback_drain(
        store, NOW + 30, voiced=lambda _s, _r: None, delivered_at=_delivered(NOW + 25),
    )
    assert out["pending"] == 1 and out["unheard"] == 0
    assert residents.read_state(store, residents.WRITEBACK_STATE)["pending"], \
        "the entry is still there for the next pass"


def test_a_mark_that_never_lands_is_counted_as_not_heard(store):
    """Past the horizon a NULL is a mark that never arrived, not a long reply:
    no moment, and counted apart from an honest `False`."""
    pending(store)
    out = residents.writeback_drain(
        store, NOW + 400, voiced=lambda _s, _r: None,
        delivered_at=_delivered(NOW + 400 - residents.OUTCOME_HORIZON_S - 1),
    )
    assert out["unheard"] == 1
    assert out["dropped"] == 0, "a missing mark is not a realization decided against"
    assert out["written"] == 0
    moments = [
        r for r in store.query("ledger", where={"source": "memory"}, limit=50)
        if r["json"].get("event") == "mark_moment"
    ]
    assert moments == [], "no confab-laundering: an unheard realization folds nothing"


def test_the_unheard_count_is_recorded_where_it_can_be_seen(store):
    """"Recorded as such": a climbing number here means the recorder is broken,
    so it has to survive the pass that noticed it."""
    pending(store)
    residents.writeback_drain(
        store, NOW + 400, voiced=lambda _s, _r: None,
        delivered_at=_delivered(NOW + 100),
    )
    state = residents.read_state(store, residents.WRITEBACK_STATE)
    assert state["unheard_total"] == 1
    last = state["unheard_last"][-1]
    assert last["run_id"] == "r1" and last["faculty"] == "loom"
    assert last["age_s"] == 300.0
    assert state["pending"] == [], "and it is not left pending as well as counted"


def test_a_proposal_never_delivered_still_waits_for_its_give_up(store):
    """The horizon is for a delivery with no mark. A proposal with no delivering
    turn at all is a different silence and keeps `VOICED_GIVEUP_S`: it may still
    be sitting behind other speech."""
    pending(store)
    out = residents.writeback_drain(
        store, NOW + 400, voiced=lambda _s, _r: None,
        delivered_at=lambda _s, _r: None,
    )
    assert out["pending"] == 1 and out["unheard"] == 0


def test_the_delivered_at_reader_reads_a_real_turn(store):
    """The default `delivered_at`, against a row the store stamped itself."""
    import time

    _delivering_turn(store, "r1", None)
    at = residents.delivered_at_of(store, "r1")
    assert at is not None and abs(at - time.time()) < 60
    assert residents.delivered_at_of(store, "no-such-run") is None
    assert residents.delivery_of(store, "r1")["source_proposal_run"] == "r1"


def test_the_horizon_is_a_knob(monkeypatch):
    """`BRAIN_DRAIN_OUTCOME_HORIZON_S`, because the margin is not wide: the
    longest reply measured on either box ran 137.3 s of wall clock against this
    180 s (`bench/21/partB/12-turn-rows.txt` turn 2898)."""
    assert residents._outcome_horizon() == 180.0
    monkeypatch.setenv(residents.OUTCOME_HORIZON_ENV, "240")
    assert residents._outcome_horizon() == 240.0
    monkeypatch.setenv(residents.OUTCOME_HORIZON_ENV, "not a number")
    assert residents._outcome_horizon() == 180.0, "a bad value falls back, loudly"


def test_the_horizon_does_not_disturb_the_outcomes_that_do_answer(store):
    """`spoken` and `cut` still fold, `cancelled` and `silent` still drop, and
    none of them consults the horizon."""
    for outcome, folds in (("spoken", 1), ("cut", 1), ("cancelled", 0), ("silent", 0)):
        with Store.open(":memory:") as fresh:
            fresh.day_boundary(writer="test", session_id="reachy")
            pending(fresh)
            _delivering_turn(fresh, "r1", outcome)
            out = residents.writeback_drain(
                fresh, NOW + 30, delivered_at=_delivered(NOW - 10_000),
            )
            assert out["written"] == folds, outcome
            assert out["unheard"] == 0, outcome


def test_the_drain_over_a_fixture_day_of_replies(store):
    """One pass over a day shaped like task 20's: six reflective carriers fired,
    delivered, and answered by the six things `speech_outcome` can be.

    The per-case tests above each hold one branch still; this one is the whole
    tally in a single pass, which is the thing that would actually be wrong if
    two branches shared a counter -- the defect Part A found on the console's
    speech page, in the drain's shape.
    """
    day = [
        ("loom", "spoken", "written"),
        ("reverie", "cut", "written"),
        ("loom", "cancelled", "dropped"),
        ("preoccupation", "silent", "dropped"),
        ("reverie", None, "unheard"),      # delivered, mark never landed
        ("loom", "missing", "pending"),    # never delivered at all
    ]
    for i, (faculty, outcome, _) in enumerate(day):
        pending(store, faculty=faculty, run_id=f"p{i}", at=NOW, text=f"thread {i}")
        if outcome != "missing":
            _delivering_turn(store, f"p{i}", outcome)

    # Every delivery started five minutes ago, past the 180 s horizon. The stub
    # overrides only the clock: it asks the real reader whether a delivering
    # turn exists at all, because "delivered five minutes ago" and "never
    # delivered" are the two answers this pass has to keep apart, and a stub
    # that returned a time for `p5` would be asserting the bug away.
    def delivered_five_minutes_ago(st, run_id):
        return None if residents.delivered_at_of(st, run_id) is None else NOW + 100

    out = residents.writeback_drain(
        store, NOW + 400, delivered_at=delivered_five_minutes_ago,
    )

    expected = {"written": 0, "dropped": 0, "unheard": 0, "pending": 0,
                "waiting": 0, "off": 0}
    for _, _, counter in day:
        expected[counter] += 1
    assert out == expected

    moments = [
        r for r in store.query("ledger", where={"source": "memory"}, limit=50)
        if r["json"].get("event") == "mark_moment"
    ]
    assert sorted(m["json"]["source"] for m in moments) == ["loom", "reverie"], \
        "only the two that were heard folded back"

    state = residents.read_state(store, residents.WRITEBACK_STATE)
    assert state["unheard_total"] == 1
    assert [e["run_id"] for e in state["unheard_last"]] == ["p4"]
    assert [e["run_id"] for e in state["pending"]] == ["p5"], \
        "the undelivered one is the only thing still waiting"


# ================================================================= TASK 190
# THE READER'S LIMIT WENT UNDER THE TABLE


#: The four loom arms these reads were written around (loom's old `ARM_CAP`,
#: gone since BRIEF 590).
LOOM_ARMS = 4


def test_the_curiosity_read_is_not_capped_under_its_own_table(store):
    """`read_curiosities` carried `limit=200` with the `curiosity.` prefix as
    its only predicate. On gx10-1 2026-10-15 there were 277 such rows: 77
    were invisible to every caller, `live_arms` among them, and the arm
    counts agreed with a direct SQL census only because all 77 cut off
    happened to be in the non-arm bucket -- `order="key"` and `loom-` sorting
    early. The first arm to sort past the cut would have been dropped from
    its own cap in silence.

    So: more rows than the old cap, with the arms placed where the cut used
    to fall. The read sees all of them and `live_arms` sees the arms.
    """
    #: `order="key"` and `z` sorts after `loom-`, so the old `limit=200` cut
    #: here; `curiosity.z...` are not arms and the arms must survive anyway.
    for i in range(300):
        curiosity(store, f"curiosity.z{i:04d}", question=f"z{i}", salience=0.1,
                  last_decay_ts=NOW, last_touched_ts=NOW)
    for i in range(LOOM_ARMS):
        residents.arm_curiosity(
            store, now=NOW, faculty="loom", kind="loom", arm_id=f"loom-{i}", question=f"q{i}",
            watch_terms=["kettle"], refractory_s=600.0,
        )
    rows = residents.read_curiosities(store)
    assert len(rows) == 300 + LOOM_ARMS, "the whole table, with no cap"
    assert len(residents.live_arms(store, "loom-", NOW)) == LOOM_ARMS

    #: And with the arms sorting AFTER the filler, which is the arrangement
    #: the old cap would have silently lost. `a` sorts before `loom-`.
    for i in range(300):
        curiosity(store, f"curiosity.a{i:04d}", question=f"a{i}", salience=0.1,
                  last_decay_ts=NOW, last_touched_ts=NOW)
    assert len(residents.live_arms(store, "loom-", NOW)) == LOOM_ARMS, \
        "an arm past the old cut is still its faculty's arm"
    assert len(residents.read_curiosities(store)) == 600 + LOOM_ARMS


def test_the_faculty_prefix_goes_into_the_where(store):
    """The predicate and the prefix in the WHERE, the limit after them: a
    caller's own bound then bounds its own population and not everybody's.
    Driven with a limit SMALLER than the filler, which the prefixed read must
    be unaffected by."""
    for i in range(50):
        curiosity(store, f"curiosity.a{i:04d}", question=f"a{i}", salience=0.1,
                  last_decay_ts=NOW, last_touched_ts=NOW)
    for i in range(LOOM_ARMS):
        residents.arm_curiosity(
            store, now=NOW, faculty="loom", kind="loom", arm_id=f"loom-{i}", question=f"q{i}",
            watch_terms=["kettle"], refractory_s=600.0,
        )
    assert len(residents.read_curiosities(store, limit=10)) == 10, "an unprefixed cap bites"
    narrowed = residents.read_curiosities(store, limit=10, prefix="loom-")
    assert len(narrowed) == LOOM_ARMS, "the prefix is in the WHERE, so the cap is not reached"
    assert all(k.startswith("curiosity.loom-") for k, _ in narrowed)
    assert len(residents.read_curiosities(store, prefix="reverie-")) == 0


def test_a_caller_that_reaches_its_limit_is_told(store, caplog):
    """A silent truncation is the fault itself. `CURIOSITY_SOFT_MAX` is the
    same warning for the unbounded read."""
    import logging

    for i in range(20):
        curiosity(store, f"curiosity.a{i:04d}", question=f"a{i}", salience=0.1,
                  last_decay_ts=NOW, last_touched_ts=NOW)
    with caplog.at_level(logging.WARNING, logger="mind.residents"):
        residents.read_curiosities(store, limit=5)
    assert any("hit its limit" in r.getMessage() for r in caplog.records)
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="mind.residents"):
        residents.read_curiosities(store)
    assert not caplog.records, "an unbounded read under the ceiling says nothing"
    assert residents.CURIOSITY_SOFT_MAX == 2000
