"""Loom: the arm-and-fire mechanism, its grounding gate and its cap.

`docs/rules/mind-faculties.md` s10.1, and s10's table for the refractory, the
phase offset and the arm cap. Reverie is the same mechanism with a second
`Spec` and is tested in `test_mind_reverie.py`.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import MISSING as _MISSING
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import iso

from mind import loom, residents

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def beats(store, n=3, *, text="the kettle boiled twice before he came back"):
    return [residents.admit_moment(store, f"{text} ({i})", now=NOW - 60 * (n - i),
                                   source="felt_unnamed") for i in range(n)]


def answer(ids, terms=("kettle",), realization="he waits for the kettle"):
    return {"realization": realization, "beat_ids": ids, "watch_terms": list(terms)}


# --------------------------------------------------------------- constants


def test_constants_carry_verbatim():
    """s10's table: loom is 900 s, offset 0, four live arms, 10800 s
    opportunity refractory; `iv_loom_writeback` is True in code."""
    assert loom.REFRACTORY_S == 900.0
    assert loom.OFFSET_S == 0.0
    assert loom.ARM_CAP == 4
    assert loom.OPPORTUNITY_REFRACTORY_S == 10800.0
    assert loom.WRITEBACK_DEFAULT is True
    assert (loom.TIER, loom.PRIORITY) == ("b", 1)
    assert (loom.MOMENTS_S, loom.LIVED_S) == (3 * 86400.0, 5 * 86400.0)


def test_the_knob_defaults_to_the_recorded_live_value():
    """All five are default-OFF in code (2026-06-30), but arch.md s3.9 records
    that Loom, Reverie and Preoccupation "have since earned arm-and-fire voice
    paths" -- which is the live value the port defaults to."""
    assert loom.ENABLED_DEFAULT is True


# ---------------------------------------------------------------- prepare


def test_no_substrate_no_pass(store):
    assert loom.prepare(store, NOW) is None


def test_three_beats_are_enough(store):
    beats(store, 3)
    pass_ = loom.prepare(store, NOW)
    assert pass_ is not None
    assert len(pass_.beats) == 3
    assert pass_.tier == "b" and pass_.priority == 1


def test_the_arm_cap_is_checked_before_the_model_call(store):
    """`curiosity.py:576-591` and the 2026-07-03 REFLECTIVE_CAP reason: "26
    arms went straight to archived" -- an arm the budget would abandon on
    write is a call nobody needed."""
    beats(store, 5)
    for i in range(loom.ARM_CAP):
        residents.arm_curiosity(
            store, now=NOW, faculty="loom", kind="loom", arm_id=f"loom-{i}", question=f"q{i}",
            watch_terms=["kettle"], refractory_s=loom.OPPORTUNITY_REFRACTORY_S,
        )
    assert loom.prepare(store, NOW) is None


def test_an_archived_arm_does_not_count_against_the_cap(store):
    beats(store, 5)
    for i in range(loom.ARM_CAP):
        residents.arm_curiosity(
            store, now=NOW, faculty="loom", kind="loom", arm_id=f"loom-{i}", question=f"q{i}",
            watch_terms=["kettle"], refractory_s=loom.OPPORTUNITY_REFRACTORY_S,
        )
    residents.drop_curiosity(store, "curiosity.loom-0", NOW, "test")
    assert loom.prepare(store, NOW) is not None


# ------------------------------------------------------------- the arm


def test_a_grounded_realization_arms_a_durable_curiosity(store):
    """`inner_voice.py:655`, `curiosity.py:50-59`: salience 0.5, a trigger of
    `{verbs: [], classes: watch_terms, refractory_s: opp_refract}`."""
    ids = [f"m{i}" for i in beats(store, 3)]
    pass_ = loom.prepare(store, NOW)
    out = loom.apply(store, NOW, answer(ids), pass_)
    row = store.get("state", out["armed"])["json"]
    assert out["armed"].startswith("curiosity.loom-")
    assert row["salience"] == 0.5
    assert row["ephemeral"] is False
    assert row["origin"] == "loom"
    assert row["trigger"] == {
        "verbs": [], "classes": ["kettle"], "person": None, "refractory_s": 10800.0,
    }


GROUNDING_CASES = [
    ("a fabricated anchor arms nothing", ["m9999"], ("kettle",), "no cited anchor resolves"),
    ("a watch term that traces to nothing arms nothing", None, ("submarine",),
     "no watch term traces to a cited beat"),
    ("no watch terms at all arms nothing", None, (), "no watch term traces to a cited beat"),
]


@pytest.mark.parametrize(
    "name,ids,terms,why", GROUNDING_CASES, ids=[c[0] for c in GROUNDING_CASES]
)
def test_the_grounding_gate_refuses(store, name, ids, terms, why):
    """`inner_voice.py:616-667`: "a glib analogy armed on a fabricated id can
    never reach behavior"."""
    real = [f"m{i}" for i in beats(store, 3)]
    pass_ = loom.prepare(store, NOW)
    out = loom.apply(store, NOW, answer(ids if ids is not None else real, terms), pass_)
    assert out["armed"] is None
    assert out["why"] == why
    assert not [k for k, _ in residents.read_curiosities(store)]


EMPTY_CASES = [
    ("no answer at all", None, "no answer"),
    ("an empty realization", {"realization": "", "beat_ids": [], "watch_terms": []},
     "nothing connected"),
]


@pytest.mark.parametrize("name,reply,why", EMPTY_CASES, ids=[c[0] for c in EMPTY_CASES])
def test_an_empty_pass_is_recorded_not_dropped(store, name, reply, why):
    beats(store, 3)
    pass_ = loom.prepare(store, NOW)
    out = loom.apply(store, NOW, reply, pass_)
    assert out["why"] == why
    row = store.query("ledger", where={"source": "loom"}, order="id desc", limit=1)[0]
    assert row["json"]["event"] == "reflective_pass"
    assert row["json"]["family"] == "loom"


# ------------------------------------------------------------ the writeback


def test_a_fire_records_a_pending_writeback(store):
    """`IV:2395-2403`: the reflective fire ledger the voiced gate drains."""
    entry = loom.fired(store, NOW, arm_id="loom-1", run_id="r1", text="he waits")
    assert entry["faculty"] == "loom" and entry["run_id"] == "r1"
    from mind.common import read_state

    assert len(read_state(store, residents.WRITEBACK_STATE)["pending"]) == 1


def test_only_a_voiced_realization_folds_back(store):
    """`inner_voice.py:515-526`: "no confab-laundering of glib thoughts"."""
    loom.fired(store, NOW, arm_id="loom-1", run_id="r1", text="he waits for the kettle")
    residents.writeback_drain(store, NOW + 30, voiced=lambda _s, _r: False)
    assert not _moments(store)
    loom.fired(store, NOW, arm_id="loom-2", run_id="r2", text="he waits for the kettle")
    residents.writeback_drain(store, NOW + 30, voiced=lambda _s, _r: True)
    assert [m["source"] for m in _moments(store)] == ["loom"]


def _moments(store):
    return [
        r["json"] for r in store.query("ledger", where={"source": "memory"}, limit=50)
        if r["json"].get("event") == "mark_moment"
    ]


# ---------------------------------------------------------------- the tick


def test_tick_without_a_model_does_nothing(store):
    beats(store, 3)
    assert loom.tick(store, NOW)["skipped"] == "no model"


def test_tick_end_to_end(store):
    ids = [f"m{i}" for i in beats(store, 3)]
    out = loom.tick(store, NOW, ask=lambda _p: answer(ids))
    assert out["armed"]


# ------------------------------------------------------------- the nightly


def test_the_nightly_counts_the_live_arms_on_the_target_date(store):
    from mind import nightly as nightly_mod

    residents.arm_curiosity(
        store, now=NOW, faculty="loom", kind="loom", arm_id="loom-1", question="q",
        watch_terms=["kettle"], refractory_s=loom.OPPORTUNITY_REFRACTORY_S,
    )
    row = loom.nightly(store, None, _dt.date(2026, 9, 6))
    #: EQUALITY AND NOT CONTAINMENT, which is why task 178 made this red: a new
    #: key in the digest has to be decided here rather than appearing. The arm
    #: above is written with no `expires_in_s` (this fixture calls
    #: `arm_curiosity` directly, as preoccupation and any future faculty may),
    #: so it is live and NOT expired -- an arm with no shelf life is not an
    #: expired arm, which is the distinction `expired_arms` is built on.
    assert row == {"date": "2026-09-06", "faculty": "loom", "live_arms": 1,
                   "expired_arms": 0, "cap": 4, "arm_ttl_s": loom.ARM_TTL_S}
    nightly_mod.unregister("loom")
    loom.register_faculties()
    assert nightly_mod.get("loom").tier == "b"
    nightly_mod.unregister("loom")


def test_an_arm_that_expired_before_the_target_date_is_not_live(store):
    store.set(
        "state",
        "curiosity.loom-old",
        {"json": {"question": "q", "salience": 0.5, "expires_at": iso(NOW - 10)}},
        writer="test",
    )
    assert loom.nightly(store, None, _dt.date(2026, 9, 7))["live_arms"] == 0


# =========================================================================
# TASK 178: THE ARM HAS A SHELF LIFE, SO THE CAP TURNS OVER
# =========================================================================
#
# Before 178, `apply` called `arm_curiosity` with no `expires_in_s`, the
# writer's default was None, and `live_arms` therefore never dropped one. The
# cap was released only by `DURABLE_ABANDON_S` (30 days untouched) or by the
# arm being VOICED -- which is how RRRobot drained it, and which nothing does
# here while speech is gated. Measured on gx10-1 2026-10-14: 4 of 4 loom arms
# and 3 of 3 reverie arms held since 2026-10-02, every pass since returning
# `nothing to work on`. Four and three thoughts per thirty days, by
# construction and not by anything going wrong.


def _arm_through_a_pass(store, at, *, text, expect_armed=True):
    """Arm by driving `prepare` + `apply`, never by calling the writer.

    A fixture that called `arm_curiosity` directly would choose its own
    `expires_in_s` and so could not see whether the FACULTY passes one -- which
    is the entire defect. This drives the production path.
    """
    #: THE BEATS ARE ADMITTED AT `at`, NOT AT `NOW`, and the first version of
    #: this helper used the module's `beats()`, which hardcodes NOW. At
    #: `NOW + ARM_TTL_S` that made `prepare` return None for the SUBSTRATE and
    #: the arm read as "the cap refused" -- a right answer from the wrong
    #: clause, which would have passed as evidence for the fix.
    #:
    #: It is not an artefact of the fixture. Loom's shelf life IS `LIVED_S`, so
    #: an arm expires exactly as the beats it rested on leave the window: the
    #: faculty can only replace the thought if NEW life has happened since,
    #: which is the intended behaviour and is why the arm is not simply
    #: re-derived from the same record.
    ids = [f"m{i}" for i in (
        residents.admit_moment(store, f"{text} ({i})", now=at - 60 * (3 - i),
                               source="felt_unnamed")
        for i in range(3)
    )]
    pass_ = loom.prepare(store, at)
    assert pass_ is not None, "the cap refused before the arm could be written"
    out = loom.apply(store, at, answer(ids, realization=text), pass_)
    #: **ASSERTED, BECAUSE THE FIRST VERSION DID NOT AND EVERY ARM WAS SILENTLY
    #: REFUSED.** `answer()` defaults its watch terms to ("kettle",), the
    #: grounding gate requires the terms to appear in the cited beats, and my
    #: beat text said "a pattern he repeats" -- so `apply` returned
    #: `armed: None` with a `why`, the helper returned it happily, and the cap
    #: test read `live_arms == 0` as the cap failing to fill. A helper that
    #: builds the state a test depends on asserts it built it; otherwise the
    #: test measures the helper.
    if expect_armed:
        assert out["armed"], out
    return out


#: **FOUR REALIZATIONS THAT ARE FOUR THOUGHTS**, each sharing the grounding
#: gate's watch term (`kettle`) with the cited beats and nothing else with its
#: siblings, so `cooling.near_duplicate` lets all four through and the cap can
#: still be filled. Task 310 / results 309 option 1.
CAP_FILLERS = (
    "he waits by the kettle rather than sitting down",
    "the kettle is the only appliance he talks to",
    "every kettle boil lands between two of his questions",
    "a cold kettle in the morning means he slept badly",
)


def test_AN_ARM_CARRIES_THE_FACULTYS_SHELF_LIFE_and_before_178_carried_none(store):
    """The arm's own row, read at the writer rather than inferred from the cap."""
    _arm_through_a_pass(store, NOW, text="he waits for the kettle")
    (_key, row), = residents.live_arms(store, "loom-", NOW)
    assert row.get("expires_at"), "the arm carries no expiry: 178's defect"
    #: THE VALUE, not merely its presence: a shelf life of zero would also be
    #: "carried" and would expire the arm the instant it was written.
    assert residents.epoch(row["expires_at"]) == pytest.approx(NOW + loom.ARM_TTL_S)


def test_THE_CAP_TURNS_OVER_ONCE_THE_SHELF_LIFE_ELAPSES(store):
    """**THE DEFECT, DRIVEN.** Four arms fill the cap; a fifth pass is refused;
    the clock advances past the shelf life and the fifth pass is admitted.

    Reverse-apply (drop `expires_in_s=spec.arm_ttl_s` from `apply`) and the
    last assertion fails: `prepare` returns None at NOW + ARM_TTL_S + 1 and at
    every later instant short of 30 days, which is the live behaviour gx10-1
    measured.
    """
    #: **FOUR DISTINCT THOUGHTS, AND THAT IS TASK 310's DOING.** This read
    #: `f"the kettle, a pattern he repeats ({i})"` four times: the index is one
    #: character and falls out of the tokeniser, so all four were the same
    #: realization in different words -- which is precisely the shape results
    #: 309 found filling the live cap, and `apply` now refuses it at the arm.
    #: Filling the cap takes four thoughts that differ.
    for i, text in enumerate(CAP_FILLERS):
        _arm_through_a_pass(store, NOW + i, text=text)
    assert len(residents.live_arms(store, "loom-", NOW)) == loom.ARM_CAP
    #: The cap is full, so the fifth pass is refused -- correctly, and this is
    #: the one reading that was the same before and after 178.
    assert loom.prepare(store, NOW + loom.ARM_CAP) is None

    #: PAST THE LAST ARM'S EXPIRY, not the first's. The four are armed one
    #: second apart, so `NOW + ARM_TTL_S + 1` expires exactly two of them and
    #: the count read 2 against a cap of 4 -- the test catching its own
    #: arithmetic rather than the code's.
    later = NOW + loom.ARM_CAP + loom.ARM_TTL_S + 1.0
    assert residents.live_arms(store, "loom-", later) == []
    assert len(residents.expired_arms(store, "loom-", later)) == loom.ARM_CAP

    #: **`prepare` HAS TWO REFUSAL CLAUSES AND THIS TEST IS ABOUT ONE OF THEM.**
    #: At `later` the original beats have left the substrate window too --
    #: necessarily, since loom's shelf life IS `LIVED_S` -- so `prepare` still
    #: returns None, for the substrate and no longer for the cap. Asserted
    #: first, so the confound is named rather than discovered:
    assert loom.prepare(store, later) is None  # the substrate, not the cap

    #: New life happens, which in production is continuous and here is three
    #: beats. NOW the cap is the only clause left, and it is the one 178
    #: changed.
    for i in range(3):
        residents.admit_moment(store, f"the kettle, later life ({i})",
                               now=later - 60 * (3 - i), source="felt_unnamed")
    assert loom.prepare(store, later) is not None, (
        "the cap never turns over: the arms are live for ever (178's defect)"
    )


def test_A_PASS_LET_THROUGH_BY_AN_EXPIRY_SAYS_SO_ON_ITS_ROW(store):
    """Step 2: an expired arm is recorded, not vanished. `live_arms` drops one
    silently, which is right for a cap and wrong for a record -- a faculty
    whose every thought aged out unspoken reads from the ledger exactly like
    one that is working."""
    #: Four distinct thoughts, for `CAP_FILLERS`' reason above.
    for i, text in enumerate(CAP_FILLERS):
        _arm_through_a_pass(store, NOW + i, text=text)
    #: PAST THE LAST ARM'S EXPIRY, not the first's. The four are armed one
    #: second apart, so `NOW + ARM_TTL_S + 1` expires exactly two of them and
    #: the count read 2 against a cap of 4 -- the test catching its own
    #: arithmetic rather than the code's.
    later = NOW + loom.ARM_CAP + loom.ARM_TTL_S + 1.0
    out = _arm_through_a_pass(store, later, text="the kettle again, something new")
    assert out["expired"] == loom.ARM_CAP, out
    #: AND ON A PASS THAT FOUND NOTHING, because the audit question is "how
    #: many thoughts expired unspoken" and a pass that expired four arms and
    #: then failed its grounding gate must not drop the four.
    pass_ = loom.prepare(store, later + 1.0)
    assert pass_ is not None
    empty = loom.apply(store, later + 1.0, {"realization": ""}, pass_)
    assert empty["armed"] is None and empty["why"] == "nothing connected"
    assert empty["expired"] == loom.ARM_CAP, empty


def test_AN_ARM_WITH_NO_EXPIRY_IS_NOT_AN_EXPIRED_ARM(store):
    """`expired_arms` is NOT the complement of `live_arms`, and the difference
    is the population preoccupation writes: an arm with no `expires_at` is
    live for ever by design, and counting it as expired would report every
    faculty that does not use a shelf life as starving."""
    residents.arm_curiosity(
        store, now=NOW, faculty="loom", kind="loom", arm_id="loom-noexpiry", question="q",
        watch_terms=["kettle"], refractory_s=loom.OPPORTUNITY_REFRACTORY_S,
    )
    far = NOW + 10 * loom.ARM_TTL_S
    assert len(residents.live_arms(store, "loom-", far)) == 1
    assert residents.expired_arms(store, "loom-", far) == []


def test_AN_ARCHIVED_ARM_IS_DISPOSED_OF_AND_NOT_EXPIRED(store):
    """The other half of the same distinction: `expired_arms` counts arms
    nothing ever did anything with, so an arm that was voiced, resolved or
    abandoned is excluded even after its shelf life passes. Otherwise the
    audit's "expired unspoken" would count the spoken ones too."""
    _arm_through_a_pass(store, NOW, text="he waits for the kettle")
    (key, _row), = residents.live_arms(store, "loom-", NOW)
    residents.drop_curiosity(store, key, NOW, "test")
    #: PAST THE LAST ARM'S EXPIRY, not the first's. The four are armed one
    #: second apart, so `NOW + ARM_TTL_S + 1` expires exactly two of them and
    #: the count read 2 against a cap of 4 -- the test catching its own
    #: arithmetic rather than the code's.
    later = NOW + loom.ARM_CAP + loom.ARM_TTL_S + 1.0
    assert residents.expired_arms(store, "loom-", later) == []


def test_THE_TWO_FACULTIES_CHOSE_DIFFERENT_SHELF_LIVES_and_said_why(store):
    """Step 1 asks for a per-faculty constant WITH ITS REASON, so the pin is on
    the relationship the reasons claim, not on the two numbers alone: a
    realisation about a pattern in the lived record keeps longer than a wish.

    Loom's equals `LIVED_S`, which is the window its substrate is drawn from --
    when the arm expires, the record it was derived from has itself turned
    over. Reverie's equals preoccupation's `ARM_TTL_S`, the precedent for a
    wish. Both are asserted against their SOURCES and not retyped, so a change
    to either source moves this test rather than leaving it stale.
    """
    from mind import preoccupation, reverie

    assert loom.ARM_TTL_S == loom.LIVED_S
    assert reverie.ARM_TTL_S == preoccupation.ARM_TTL_S
    assert reverie.ARM_TTL_S < loom.ARM_TTL_S, "a wish must not outlive a pattern"
    #: AND THE FIELD IS REQUIRED ON THE SPEC, so a third faculty cannot inherit
    #: "for ever" by omission the way loom and reverie did.
    assert "arm_ttl_s" not in loom.Spec.__dataclass_fields__ or \
        loom.Spec.__dataclass_fields__["arm_ttl_s"].default is _MISSING

