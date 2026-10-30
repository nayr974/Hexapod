"""The hypothesis ledger: the tally, the bar, the demotion and the decay.

`docs/rules/mind-faculties.md` s10.4 (`beliefs.py`, `inner_voice.py:920-924`).

Graduation is tested **against a fixture**, deliberately. The extraction
measured it inert -- arch.md, quoted in the rules: "under these constants
nothing graduates on realistic behavior (best in-gate edge ~= 0.068 vs the
0.25 bar)" -- so a test that waited for real tallies to graduate would be a
test that never ran the rule. The fixture is a store hand-built to sit one
step over each of the three thresholds, and the last test here asserts the
inertness itself.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import read_state, write_state

from mind import belief

TZ = ZoneInfo("America/Vancouver")


def at(hour, minute=0, day=7):
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


NOON = at(12)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def fixture(store, *, alpha, beta, occ, tot, bucket="morning", event="music_start",
            status=belief.EARNING, verdict=None):
    """One cell and its marginal, placed exactly where the test needs them."""
    write_state(
        store,
        belief.STATE,
        {
            "conjectures": {
                belief.cell_key(bucket, event): {
                    "alpha": alpha, "beta": beta, "status": status, "verdict": verdict,
                }
            },
            "marginals": {event: {"occ": occ, "tot": tot}},
        },
        writer="test",
    )


# --------------------------------------------------------------- constants


def test_constants_carry_verbatim():
    """s10.4: 900 s windows, a 450 s floor, 48 samples, a 0.25 margin, a base
    band of [0.02, 0.30], demotion under 0.15, decay 0.98."""
    assert belief.WINDOW_S == 900.0
    assert belief.MIN_GAP_S == 450.0
    assert belief.MIN_SAMPLES == 48
    assert belief.MARGIN == 0.25
    assert (belief.BASE_LO, belief.BASE_HI) == (0.02, 0.30)
    assert belief.DEMOTE_BELOW == 0.15
    assert belief.DECAY == 0.98
    assert (belief.REFRACTORY_S, belief.OFFSET_S) == (900.0, 600.0)
    assert belief.REFRACTORY_S == belief.WINDOW_S, "the refractory IS one tally window"


def test_the_knob_default_is_on_since_332():
    """**FLIPPED BY BRIEF 332, 2026-10-30, under Ryan's decision 83.** This read
    `assert belief.ENABLED_DEFAULT is False` over "Code default False
    (`iv_hypothesis_ledger`), and arch.md s3.9 does not list it among the three
    that earned a voice path. Graduation is measured inert, which is the second
    reason."

    **THE SECOND REASON STILL STANDS AND IS NOT WHAT CHANGED.** Graduation is
    still measured inert and `test_a_realistic_tally_run_graduates_nothing`
    below is still green: what 332 turns on is the LEDGER -- cells that earn
    and a marginal per event -- not a voice. The first reason, a default with
    no decision behind it, is what decision 83 answers."""
    assert belief.ENABLED_DEFAULT is True


BUCKET_CASES = [
    ("05:00 is morning", 5, "morning"),
    ("11:59 is morning", 11, "morning"),
    ("12:00 is afternoon", 12, "afternoon"),
    ("16:00 is afternoon", 16, "afternoon"),
    ("17:00 is evening", 17, "evening"),
    ("21:00 is evening", 21, "evening"),
    ("22:00 is night", 22, "night"),
    ("04:00 is night, wrapping", 4, "night"),
]


@pytest.mark.parametrize("name,hour,bucket", BUCKET_CASES, ids=[c[0] for c in BUCKET_CASES])
def test_the_four_buckets(name, hour, bucket):
    """`predict.py:92-105`: "the ONE new closed-grammar predicate axis"."""
    assert belief.bucket_of(at(hour)) == bucket


# ------------------------------------------------------------------ tally


def test_a_tally_updates_the_marginal_and_the_cell(store):
    """`beliefs.py:79-111`: "for every fixed event: marginal tot+1 (occ+1 if
    hit), conjecture alpha+1 on hit else beta+1"."""
    belief.tally(store, NOON)
    state = belief.load(store)
    assert state["marginals"]["quiet"] == {"occ": 1.0, "tot": 1.0}
    # The bucket is the WINDOW's, not the pass's: a noon pass tallies the
    # window that opened at 11:45, which is morning.
    assert state["conjectures"]["morning:quiet"]["alpha"] == 1.0
    assert state["conjectures"]["morning:exchange"]["beta"] == 1.0


def test_a_second_pass_inside_450_s_is_refused(store):
    """`beliefs.py:31`: "skip if <450 s since the last tally" -- "anti
    double-count on a post-restart re-fire"."""
    belief.tally(store, NOON)
    assert "skipped" in belief.tally(store, NOON + 449)
    assert "skipped" not in belief.tally(store, NOON + 450)


def test_the_windows_tile(store):
    """`beliefs.py:79-111`: "window = [max(now-900, last), now] so windows
    tile" -- no gap, no overlap."""
    belief.tally(store, NOON)
    second = belief.tally(store, NOON + 600)
    assert second["t0"] == NOON
    assert second["t1"] == NOON + 600


def test_the_bucket_is_taken_at_the_window_start(store):
    """A pass that fires at 05:02 for a window that began at 04:47 tallies it
    as night, not morning."""
    write_state(store, belief.STATE, {"last_tally_at": at(4, 47)}, writer="test")
    assert belief.tally(store, at(5, 2))["bucket"] == "night"


def test_an_unobservable_event_is_not_tallied(store):
    """The same re-derivation `predict.truth` records: a source that cannot be
    read is left out rather than counted as "did not happen"."""
    out = belief.tally(store, NOON)
    assert "desk_activity" not in out["observable"]
    assert "morning:desk_activity" not in belief.load(store)["conjectures"]


# ------------------------------------------------------------- graduation


GRADUATE_CASES = [
    # (name, alpha, beta, occ, tot, graduates)
    ("all three thresholds met", 40, 8, 100, 1000, True),
    ("one sample short of 48", 39, 8, 100, 1000, False),
    ("the edge one step under 0.25", 16, 32, 100, 1000, False),
    ("the base under the band", 40, 8, 1, 1000, False),
    ("the base over the band", 40, 8, 400, 1000, False),
    ("a rare cell graduates on the other side of the base", 0, 48, 250, 1000, True),
]


@pytest.mark.parametrize(
    "name,alpha,beta,occ,tot,graduates", GRADUATE_CASES, ids=[c[0] for c in GRADUATE_CASES]
)
def test_graduation_needs_all_three(store, name, alpha, beta, occ, tot, graduates):
    """`beliefs.py:32-39,114-151`: `samples >= 48`, `|cond - base| >= 0.25`,
    `base in [0.02, 0.30]`. The band "excludes the tautologies (desk_activity
    ~0.40 / quiet ~0.60, the only cells that ever cleared MARGIN)" (2026-07-03)."""
    fixture(store, alpha=alpha, beta=beta, occ=occ, tot=tot)
    out = belief.review(store, NOON)
    assert bool(out["graduated"]) is graduates


def test_the_verdicts_wording(store):
    """`beliefs.py:114-151`: "In the <bucket>, <phrase> usually|rarely (seen
    a/n; base b%)"."""
    fixture(store, alpha=40, beta=8, occ=100, tot=1000)
    belief.review(store, NOON)
    cell = belief.load(store)["conjectures"]["morning:music_start"]
    assert cell["status"] == belief.GRADUATED
    assert cell["verdict"] == "In the morning, music starts usually (seen 40/48; base 10%)"


def test_a_rare_cell_reads_rarely(store):
    fixture(store, alpha=0, beta=48, occ=250, tot=1000)
    belief.review(store, NOON)
    assert "rarely" in belief.load(store)["conjectures"]["morning:music_start"]["verdict"]


def test_a_graduation_writes_a_ledger_row(store):
    fixture(store, alpha=40, beta=8, occ=100, tot=1000)
    belief.review(store, NOON)
    rows = store.query("ledger", where={"source": "belief"}, limit=10)
    assert [r["json"]["event"] for r in rows] == ["belief_graduated"]
    assert rows[0]["json"]["family"] == "belief"


# --------------------------------------------------------------- demotion


DEMOTE_CASES = [
    ("an edge under 0.15 demotes", 40, 8, 900, 1000, True),
    ("an edge over 0.15 does not", 40, 8, 100, 1000, False),
]


@pytest.mark.parametrize(
    "name,alpha,beta,occ,tot,demotes", DEMOTE_CASES, ids=[c[0] for c in DEMOTE_CASES]
)
def test_demotion(store, name, alpha, beta, occ, tot, demotes):
    """`beliefs.py:35,134-140`: "a graduate can still die"."""
    fixture(store, alpha=alpha, beta=beta, occ=occ, tot=tot, status=belief.GRADUATED,
            verdict="a standing claim")
    out = belief.review(store, NOON)
    cell = belief.load(store)["conjectures"]["morning:music_start"]
    assert bool(out["demoted"]) is demotes
    if demotes:
        assert cell["status"] == belief.EARNING
        assert cell["verdict"] is None
        assert cell["pre_demotion_verdict"] == "a standing claim"
        assert "pre_demotion_tilt" in cell and "pre_demotion_edge" in cell


def test_demotion_is_not_gated_by_the_base_band(store):
    """`beliefs.py:35,134-140`, explicitly: "not gated by the base band"."""
    # base 0.90 is far outside [0.02, 0.30], and the cell still demotes.
    fixture(store, alpha=40, beta=8, occ=900, tot=1000, status=belief.GRADUATED,
            verdict="a standing claim")
    assert belief.review(store, NOON)["demoted"] == ["morning:music_start"]


# ------------------------------------------------------------- the decay


def test_the_decay_is_mean_preserving_and_once_a_day(store):
    """`beliefs.py:36,159-189`: x0.98 on alpha, beta, occ and tot, once per
    calendar date -- "mean-preserving; edges hold, n shrinks, so the store
    stops freezing"."""
    fixture(store, alpha=40, beta=8, occ=100, tot=1000)
    before = belief.stats(
        belief.load(store)["conjectures"]["morning:music_start"],
        belief.load(store)["marginals"]["music_start"],
    )
    belief.decay_once(store, "2026-09-07")
    assert "skipped" in belief.decay_once(store, "2026-09-07")
    after_state = belief.load(store)
    after = belief.stats(
        after_state["conjectures"]["morning:music_start"],
        after_state["marginals"]["music_start"],
    )
    assert after["samples"] == pytest.approx(before["samples"] * 0.98, abs=1e-6)
    assert after["cond"] == pytest.approx(before["cond"], abs=1e-9)
    assert after["base"] == pytest.approx(before["base"], abs=1e-9)


def test_the_nightly_decay_is_stamped_with_the_target_date(store):
    """D2/D3: the target date, not the wall clock -- a window catching up two
    nights later decays once per day it is catching up on."""
    from mind import nightly as nightly_mod

    fixture(store, alpha=40, beta=8, occ=100, tot=1000)
    belief.nightly(store, None, _dt.date(2026, 9, 5))
    assert read_state(store, belief.STATE)["last_decay_date"] == "2026-09-05"
    assert "skipped" in belief.nightly(store, None, _dt.date(2026, 9, 5))
    assert "decayed" in belief.nightly(store, None, _dt.date(2026, 9, 6))
    nightly_mod.unregister("belief")
    belief.register_faculties()
    assert nightly_mod.get("belief") is not None
    nightly_mod.unregister("belief")


# ---------------------------------------------------------- the consumers


def test_todays_graduations_are_listed_for_correspond(store):
    """`correspond.py:100-105`: "note-only; correspond lists today's
    graduations as candidates"."""
    fixture(store, alpha=40, beta=8, occ=100, tot=1000)
    belief.review(store, NOON)
    assert belief.graduations(store, "2026-09-07") == [
        "In the morning, music starts usually (seen 40/48; base 10%)"
    ]
    assert belief.graduations(store, "2026-09-06") == []


# ----------------------------------------------------------- the inertness


def test_the_measured_best_in_gate_edge_does_not_clear_the_bar():
    """arch.md, quoted in s10.4: "under these constants nothing graduates on
    realistic behavior (best in-gate edge ~= 0.068 vs the 0.25 bar)". The rule
    ships anyway, as a ledger; this test is the record of why the graduation
    above needed a fixture."""
    assert 0.068 < belief.MARGIN


def test_a_realistic_tally_run_graduates_nothing(store):
    """Forty tiling windows of the only two events this store can observe.
    `quiet` has base ~1.0 and is outside the band; nothing else has samples."""
    now = NOON
    for _ in range(40):
        belief.tick(store, now)
        now += belief.WINDOW_S
    state = belief.load(store)
    assert all(c.get("status") == belief.EARNING for c in state["conjectures"].values())
