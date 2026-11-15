"""Rhythm's rules: the folded baseline, the comparator, and the explicit null.

`docs/rules/mind-affect.md` section 6 (rules 149-164). Rule ids are in each
docstring as `[rules N, M]`.

The null gets its own section at the end, because `REWRITE-PLAN.md` 6.4 as
corrected asks for exactly one thing from this port: "The rhythm null that
predict's Brier gate scores against is partly a constant in the default
branch; the port defines the null explicitly."
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.rhythm import DayCell, Observed, Sample

from mind import rhythm

TZ = ZoneInfo("America/Vancouver")


def at(hour: int, minute: int = 0, *, day: int = 7) -> float:
    """2026-09-07 is a Monday, 2026-09-12 a Saturday."""
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


NOON = at(12)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _iso(epoch: float) -> str:
    return (
        _dt.datetime.fromtimestamp(epoch, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


# ------------------------------------------------------------- constants


def test_constants():
    """[rules 149, 150, 153, 155, 156, 157, 158, 159, 160, 161, 164] the numbers."""
    assert (rhythm.BACKFILL_STEP_S, rhythm.BACKFILL_MAX_S, rhythm.SAMPLE_BUCKET_S) == (
        600, 7200, 1800,
    )
    assert rhythm.ALPHA == 0.3
    assert rhythm.SHRINK_K == 2.0
    assert (rhythm.COARSE_MIN_N, rhythm.FINE_MIN_N) == (2, 3)
    assert (rhythm.PRESENCE_UNEXPECTED_BELOW, rhythm.ABSENCE_UNEXPECTED_ABOVE) == (0.15, 0.85)
    assert (rhythm.MUSIC_ABSENT_AT, rhythm.MUSIC_UNUSUAL_BELOW) == (0.6, 0.1)
    assert (rhythm.OBSERVE_FRESH_S, rhythm.MUSIC_RECENT_S, rhythm.HEARD_WINDOW_S) == (
        60, 2700, 1800,
    )
    assert rhythm.HEARD_UTTERANCES == 60
    assert rhythm.DEV_PERSIST_S == 600
    assert rhythm.OCCURRENCE_DEDUPE == 400
    assert (rhythm.MINT_MIN_DATES, rhythm.MINT_MIN_SPAN_DAYS) == (2, 2)
    assert rhythm.MINT_SALIENCE == 0.5
    assert rhythm.CATCHUP_DAYS == 3
    assert rhythm.ROTATE_KEEP_LINES == 20000
    assert rhythm.SKILL_MIN_N == 100


# ------------------------------------------------------------- day cells


def test_cell_key_is_weekday_class_and_hour():
    """[rule 151] the coarse cell: "so n counts DAYS, not sub-cells" (M1)."""
    assert rhythm.cell_key(at(9, day=7)) == "wkdy:9"      # Monday
    assert rhythm.cell_key(at(9, day=12)) == "wknd:9"     # Saturday
    assert rhythm.cell_class("wknd:9") == "wknd"


def test_day_cells_exclude_dark_samples():
    """[rule 149] "a window with no observation rows is EXCLUDED -- the robot
    being off is not evidence Ryan was absent (the 2026-06-11 lesson)"."""
    samples = [
        Sample(at(9), True, camera_ok=True),
        Sample(at(9, 10), False, camera_ok=False),   # not counted at all
        Sample(at(9, 20), True, camera_ok=True),
    ]
    cells = rhythm.day_cells(samples)
    assert cells["wkdy:9"].observations == 2
    assert cells["wkdy:9"].presence_p == 1.0


def test_day_cells_count_music_and_heard():
    """[rule 149] a scrobble marks the cell; utterances are counted."""
    cells = rhythm.day_cells(
        [Sample(at(20), True, camera_ok=True)],
        music_at=[at(20, 5)],
        heard_at=[at(20, 6), at(20, 7)],
    )
    assert cells["wkdy:20"].music is True
    assert cells["wkdy:20"].heard == 2


def test_transition_backfill_fills_only_empty_buckets():
    """[rule 149] a transition backfills forward, and never over an observation.

    Ten-minute steps for up to two hours past the transition, "only where no
    sample bucket (1800 s) exists", so a re-derived cell can never overwrite an
    observed one.
    """
    samples = [
        Sample(at(8, 50), False, camera_ok=True),
        Sample(at(9, 0), True, camera_ok=True),      # the transition
        Sample(at(10, 0), True, camera_ok=True),     # a real observation at 10:00
    ]
    cells = rhythm.day_cells(samples)
    assert cells["wkdy:9"].observations > 1          # 09:30 was backfilled
    assert cells["wkdy:9"].present == cells["wkdy:9"].observations
    assert cells["wkdy:10"].observations == 2        # observed, then backfilled at 10:30
    assert "wkdy:12" not in cells                    # never past BACKFILL_MAX_S


def test_empty_cell_has_no_presence_probability():
    """[rule 149] `presence_p` is None with no observations, never 0."""
    assert DayCell().presence_p is None


# ------------------------------------------------------------------ fold


def test_first_day_folds_at_alpha_one():
    """[rule 150] "a = 1 for the first day"; then 0.3 "limits single-day damage"."""
    baseline = rhythm.empty_baseline()
    rhythm.fold_day(baseline, "2026-09-07", {"wkdy:9": DayCell(observations=2, present=2)})
    assert baseline["cells_coarse"]["wkdy:9"]["presence_p"] == 1.0
    rhythm.fold_day(baseline, "2026-09-08", {"wkdy:9": DayCell(observations=2, present=0)})
    assert baseline["cells_coarse"]["wkdy:9"]["presence_p"] == pytest.approx(0.7)
    assert baseline["cells_coarse"]["wkdy:9"]["n"] == 2


def test_a_day_folds_once():
    """[rules 150, 152] `days_folded` is complete and never trimmed.

    "Opus review BUG 1: trimming ... re-folded them forever".
    """
    baseline = rhythm.empty_baseline()
    cells = {"wkdy:9": DayCell(observations=2, present=2)}
    rhythm.fold_day(baseline, "2026-09-07", cells)
    rhythm.fold_day(baseline, "2026-09-07", cells)
    assert baseline["cells_coarse"]["wkdy:9"]["n"] == 1
    assert baseline["days_folded"] == ["2026-09-07"]


def test_class_means_fold_in_parallel():
    """[rule 151] the class mean is folded alongside the cell, once per day."""
    baseline = rhythm.empty_baseline()
    rhythm.fold_day(baseline, "2026-09-07", {
        "wkdy:9": DayCell(observations=2, present=2),
        "wkdy:10": DayCell(observations=2, present=0),
    })
    assert baseline["class_means"]["wkdy"]["n"] == 2


# ------------------------------------------------------------ expectation


def test_shrink_to_the_class_mean():
    """[rule 153] `p_hat = (n*p_cell + k*p_class) / (n + k)`, k = 2.

    "shrink-to-fallback ... pseudo-count k~2"; "F2: never the cross-class hour
    average".
    """
    baseline = rhythm.empty_baseline()
    baseline["cells_coarse"] = {"wkdy:9": {"presence_p": 1.0, "n": 2, "music_p": 1.0,
                                           "music_n": 2, "heard_per_hr": 4.0, "heard_n": 2}}
    baseline["class_means"] = {"wkdy": {"presence_p": 0.0, "n": 10, "music_p": 0.0,
                                        "music_n": 10, "heard_per_hr": 0.0, "heard_n": 10}}
    out = rhythm.expected_for(baseline, "wkdy:9")
    assert out["presence_p"] == pytest.approx((2 * 1.0 + 2 * 0.0) / 4)
    assert out["n"] == 2
    assert out["source"] == "class-hour"


def test_expectation_falls_back_and_gives_up():
    """[rule 153] cell absent -> class; class absent -> cell; both absent -> None."""
    baseline = rhythm.empty_baseline()
    assert rhythm.expected_for(baseline, "wkdy:9") is None
    baseline["class_means"] = {"wkdy": {"presence_p": 0.6, "n": 5, "music_p": 0.2, "music_n": 5}}
    assert rhythm.expected_for(baseline, "wkdy:9")["presence_p"] == pytest.approx(0.6)
    baseline["class_means"] = {}
    baseline["cells_coarse"] = {"wkdy:9": {"presence_p": 0.9, "n": 3, "music_p": 0.1,
                                           "music_n": 3}}
    assert rhythm.expected_for(baseline, "wkdy:9")["presence_p"] == pytest.approx(0.9)


def test_fine_path_is_dropped():
    """[rule 154] the fine `dow:half-hour` expectation is not ported.

    Rule 151's port note is "carry the coarse path; drop the fine path" and
    rule 154's is "drop"; the constants the fine path used (`FINE_MIN_N`) are
    recorded so the rules table still matches the code.
    """
    assert not hasattr(rhythm, "expected_fine")
    assert "hour_fallback" not in rhythm.empty_baseline()


# --------------------------------------------------------------- observe


@pytest.mark.parametrize(
    ("camera_ok", "age", "identities", "uncertain", "present"),
    [
        (True, 10, 1, False, True),
        (True, 10, 0, False, False),
        (True, 10, 1, True, None),      # an uncertain identity is not evidence
        (False, 10, 1, False, None),    # "a stale/dark camera means presence is UNKNOWN"
        (True, 90, 1, False, None),
        (None, 10, 1, False, None),
    ],
)
def test_observe_presence_is_tri_state(camera_ok, age, identities, uncertain, present):
    """[rules 156, 163] "never False" on a dark camera, and one `observe`.

    Rule 163 records that `predict` read this differently -- False where rhythm
    said None -- and its port note is "re-derive to one `observe`". This is it.
    """
    room = None if camera_ok is None else {"camera_ok": camera_ok, "ts": _iso(NOON - age)}
    out = rhythm.observe(room, NOON, identities_present=identities, uncertain=uncertain)
    assert out.present is present


def test_observe_music_and_heard_windows():
    """[rule 156] music within 2700 s; utterances within 1800 s, last sixty."""
    out = rhythm.observe(
        {"camera_ok": True, "ts": _iso(NOON)}, NOON, identities_present=1,
        last_music_at=NOON - 2699,
        utterance_ts=[NOON - 100, NOON - 1799, NOON - 1801],
    )
    assert out.music_recent is True
    assert out.heard_30m == 2
    stale = rhythm.observe({"camera_ok": True, "ts": _iso(NOON)}, NOON,
                           last_music_at=NOON - 2701)
    assert stale.music_recent is False


# --------------------------------------------------------------- compare


@pytest.mark.parametrize(
    ("expected", "observed", "kinds"),
    [
        ({"presence_p": 0.1, "n": 2, "music_p": 0.0, "music_n": 0},
         Observed(True, False, 0), ["presence_unexpected"]),
        ({"presence_p": 0.9, "n": 2, "music_p": 0.0, "music_n": 0},
         Observed(False, False, 0), ["absence_unexpected"]),
        ({"presence_p": 0.5, "n": 2, "music_p": 0.7, "music_n": 2},
         Observed(True, False, 0), ["music_absent"]),
        ({"presence_p": 0.5, "n": 2, "music_p": 0.05, "music_n": 2},
         Observed(True, True, 0), ["music_unusual"]),
        ({"presence_p": 0.1, "n": 1, "music_p": 0.0, "music_n": 0},
         Observed(True, False, 0), []),                       # under COARSE_MIN_N
        ({"presence_p": 0.1, "n": 5, "music_p": 0.0, "music_n": 5},
         Observed(None, False, 0), []),                       # unknown presence yields nothing
    ],
)
def test_compare_kinds(expected, observed, kinds):
    """[rule 155] the four deviation kinds and their confidence floors."""
    assert [d.kind for d in rhythm.compare(expected, observed)] == kinds


def test_compare_without_a_baseline_says_nothing():
    """[rule 155] no expectation is not a deviation."""
    assert rhythm.compare(None, Observed(True, False, 0)) == []


# ----------------------------------------------------- persistence, ledger


def test_deviation_ripens_by_kind():
    """[rule 157] "persistence is about observed reality persisting, not which
    comparison cell"."""
    devs = [rhythm.Deviation("presence_unexpected", "here, and usually not")]
    raw, ripe = rhythm.ripen([], devs, NOON)
    assert ripe == []
    assert raw[0]["first_seen"] == NOON
    raw2, ripe2 = rhythm.ripen(raw, devs, NOON + 601)
    assert [d["kind"] for d in ripe2] == ["presence_unexpected"]
    assert raw2[0]["first_seen"] == NOON


def test_occurrence_dedupe():
    """[rule 158] one row per (kind, cell, date)."""
    rows = [{"kind": "presence_unexpected", "cell": "wkdy:9", "date": "2026-09-07"}]
    assert rhythm.occurrence_is_new(rows, "presence_unexpected", "wkdy:9", "2026-09-07") is False
    assert rhythm.occurrence_is_new(rows, "presence_unexpected", "wkdy:9", "2026-09-08") is True
    assert rhythm.occurrence_is_new(rows, "music_absent", "wkdy:9", "2026-09-07") is True


def test_mintable_needs_two_dates_over_two_days():
    """[rule 159] "coarse cells recur ~weekly-class not once-a-week, so a repeat
    is reachable" (M1). Minting itself is off by default (`rhythm_mint`)."""
    rows = [{"kind": "k", "cell": "wkdy:9", "date": "2026-09-07"}]
    assert rhythm.mintable(rows, "k", "wkdy:9") is False
    rows.append({"kind": "k", "cell": "wkdy:9", "date": "2026-09-08"})
    assert rhythm.mintable(rows, "k", "wkdy:9") is True
    same_day = [
        {"kind": "k", "cell": "wkdy:10", "date": "2026-09-07"},
        {"kind": "k", "cell": "wkdy:10", "date": "2026-09-07"},
    ]
    assert rhythm.mintable(same_day, "k", "wkdy:10") is False


# ------------------------------------------------------------------ null


def test_null_is_explicit_where_the_source_was_accidental():
    """[rule 162] the null, written down (discrepancy 6).

    The source's coarse branch never returned `heard_per_hr`, so `exchange`
    was the constant 0.25 by omission; the fine branch never folded heard
    unless a knob was on, making it 0.05. The port folds heard in the coarse
    path and states the fallback (`HEARD_PER_HR_NULL = 0.5`), which produces
    the same 0.25 -- now by decision, so the Brier comparison means something.
    """
    assert rhythm.HEARD_PER_HR_NULL == 0.5
    assert rhythm.null_probabilities(None, Observed(True, False, 0))["exchange"] == 0.25
    with_baseline = rhythm.null_probabilities(
        {"presence_p": 0.8, "music_p": 0.7, "heard_per_hr": 4.0}, Observed(True, False, 0))
    assert with_baseline["exchange"] == pytest.approx(0.9)   # capped at 0.9, then P_CEIL


def test_null_folds_heard_through_the_coarse_path():
    """[rule 162] discrepancy 6's fix, end to end: fold, expect, then the null."""
    baseline = rhythm.empty_baseline()
    rhythm.fold_day(baseline, "2026-09-07", {"wkdy:9": DayCell(observations=2, present=2, heard=3)})
    expected = rhythm.expected_for(baseline, "wkdy:9")
    assert expected["heard_per_hr"] == pytest.approx(3.0)
    assert rhythm.null_probabilities(expected, Observed(True, False, 3))["exchange"] == (
        pytest.approx(0.9)
    )


@pytest.mark.parametrize(
    ("present", "music", "key", "expected"),
    [
        (True, True, "music_start", 0.05),
        (True, False, "music_start", rhythm.MUSIC_P_NULL),
        (True, False, "leaves_room", 0.5),
        (False, False, "leaves_room", 0.05),
        (True, False, "arrives", 0.05),
        (False, False, "arrives", 0.5),
        (True, False, "desk_activity", 0.85),
        (False, False, "desk_activity", 0.05),
        (True, False, "quiet", 0.1),
        (False, False, "quiet", 0.4),
        (True, False, "drinks", 0.35),
        (False, False, "drinks", 0.05),
    ],
)
def test_null_probabilities(present, music, key, expected):
    """[rule 162] every branch of the null, with `P_FLOOR`/`P_CEIL` applied."""
    out = rhythm.null_probabilities(None, Observed(present, music, 0))
    assert out[key] == pytest.approx(expected)
    assert all(rhythm.P_FLOOR <= v <= rhythm.P_CEIL for v in out.values())


def test_consume_gate():
    """[rule 164] "the predict_consume knob is AUTHORITATIVE"."""
    assert rhythm.consumes(200, 0.1, 0.2, knob=True) is True
    assert rhythm.consumes(200, 0.1, 0.2, knob=False) is False   # the knob decides
    assert rhythm.consumes(99, 0.1, 0.2, knob=True) is False     # SKILL_MIN_N
    assert rhythm.consumes(200, 0.3, 0.2, knob=True) is False    # no skill


# ------------------------------------------------------------------ tick


def test_tick_writes_rhythm_now(store):
    """[rules 155, 156] the comparator's row: cell, expected, observed, deviations."""
    store.set("state", "state.mind.rhythm_baseline", {"json": {}}, writer="test")
    row = rhythm.tick(store, at(9), inputs=rhythm.RhythmInputs(
        room={"camera_ok": True, "ts": _iso(at(9))}, identities_present=1))
    assert row["cell"] == "wkdy:9"
    assert row["observed"]["present"] is True
    assert row["confidence"] == "none"
    saved = store.get("state", "mind.rhythm_now")
    assert saved["writer"] == "mind.rhythm"
    assert saved["json"]["v"] == 1


def test_tick_writes_a_ripe_deviation_to_the_ledger(store):
    """[rules 157, 158] the occurrence ledger is `source = "rhythm"`."""
    baseline = rhythm.empty_baseline()
    for day in (7, 8, 9):
        rhythm.fold_day(baseline, f"2026-09-0{day}", {"wkdy:9": DayCell(observations=4, present=0)})
    store.set("state", "mind.rhythm_baseline", {"json": baseline}, writer="test")

    room = {"camera_ok": True, "ts": _iso(at(9, day=10))}
    inputs = rhythm.RhythmInputs(room=room, identities_present=1)
    first = rhythm.tick(store, at(9, day=10), inputs=inputs)
    assert [d["kind"] for d in first["deviations_raw"]] == ["presence_unexpected"]
    assert first["deviations"] == []
    assert store.query("ledger", where={"source": "rhythm"}) == []

    later = at(9, 11, day=10)
    inputs = rhythm.RhythmInputs(room={"camera_ok": True, "ts": _iso(later)},
                                 identities_present=1)
    second = rhythm.tick(store, later, inputs=inputs)
    assert [d["kind"] for d in second["deviations"]] == ["presence_unexpected"]
    rows = store.query("ledger", where={"source": "rhythm"})
    assert len(rows) == 1
    assert rows[0]["json"] == {"event": "deviation", "ts": later, "date": "2026-09-10",
                               "kind": "presence_unexpected", "cell": "wkdy:9"}

    third = at(9, 22, day=10)
    rhythm.tick(store, third, inputs=rhythm.RhythmInputs(
        room={"camera_ok": True, "ts": _iso(third)}, identities_present=1))
    assert len(store.query("ledger", where={"source": "rhythm"})) == 1   # deduped


def test_rotation_is_store_retention_not_a_job(store):
    """[rule 161] "re-derive as store retention", and the store never prunes.

    Store contract rule 2: `turns`, `runs`, `tool_calls` and `ledger` "are
    never pruned by the brain"; a nightly archive job to a dated file is the
    contract's own answer. So the 20,000-line rotation is recorded as a
    constant and not implemented, and rhythm's nightly no longer rotates
    `mood_history` for mood.
    """
    assert rhythm.ROTATE_KEEP_LINES == 20000
    assert not hasattr(rhythm, "rotate")


def test_the_nightly_folds_only_unfolded_past_days_capped_at_three(store):
    """[rule 160] "fold every unfolded past day, catch-up capped at the last 3".

    Today is never in the list: rule 152 makes `days_folded` permanent, so a
    fold of a partial day could not be corrected by the evening.
    """
    from datetime import date

    baseline = rhythm.empty_baseline()
    target = date(2026, 9, 10)
    assert rhythm.unfolded_days(baseline, target) == ["2026-09-07", "2026-09-08", "2026-09-09"]
    baseline["days_folded"] = ["2026-09-08"]
    assert rhythm.unfolded_days(baseline, target) == ["2026-09-07", "2026-09-09"]
    assert target.isoformat() not in rhythm.unfolded_days(baseline, target)


def test_a_day_with_no_evidence_does_not_move_the_baseline(store):
    """No perception writer is live before Phase 4 (`vitals.py`: the sampling
    clock is "absent until Phase 4"). A day with no samples must be a no-op, not
    a fold of nothing."""
    from datetime import date

    out = rhythm.nightly(store, None, date(2026, 9, 10))
    assert out["folded"] == []
    assert store.get("state", rhythm.BASELINE_STATE) is None


def test_the_mint_is_off_by_default(store):
    """[rule 159] "mint (knob off by default)". The shipped state."""
    from datetime import date

    out = rhythm.nightly(store, None, date(2026, 9, 10))
    assert out["mint_enabled"] is False
    assert out["minted"] == []


def test_the_mint_needs_two_dates_spanning_two_days_and_mints_two_of_three(store):
    """[rule 159] ">= 2 distinct dates spanning >= 2 days ... budget 2 per day".
    BRIEF 484 (4): the budget is pressure; three two-date patterns still mint
    two and the third is held by `mint_pressure`."""
    from datetime import date

    store.set("knobs", rhythm.MINT_KNOB, {"value": True}, writer="test")
    for kind in ("presence_unexpected", "absence_unexpected", "music_absent"):
        for day in ("2026-09-01", "2026-09-05"):
            store.append(
                "ledger",
                {"source": rhythm.LEDGER_SOURCE,
                 "json": {"event": "deviation", "kind": kind, "cell": "wkdy:9", "date": day}},
                writer="test",
            )
    out = rhythm.nightly(store, None, date(2026, 9, 10))
    assert out["mint_enabled"] is True
    assert len(out["minted"]) == 2
    assert [h["held_by"] for h in out["held"]] == ["mint_pressure"]


def test_every_deviation_kind_has_mint_prose(store):
    """[rule 159] "question text per kind". The four kinds are `compare`'s."""
    assert set(rhythm.MINT_QUESTIONS) == {
        "presence_unexpected", "absence_unexpected", "music_absent", "music_unusual"
    }
    assert all(q.endswith("?") for q in rhythm.MINT_QUESTIONS.values())
