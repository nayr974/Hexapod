"""Task 112 B.2: `GET /api/series/{name}`, bounded and whitelisted.

The rules, each asserted below:
  * the name is a WHITELIST key, not a query — an unknown name is 404 naming
    what exists, never an arbitrary table/column read;
  * the unit is in EVERY POINT, never inferred from the name;
  * the first-sound series are served BY ANCHOR and never pooled (results 95:
    the two differ by ~1.4 s and a pooled line looks like one quantity);
  * a truncated response SAYS SO, and says which bound stopped it;
  * ISO `ts`, no text of his, the same shedding gate, the same measured bound.
"""

from __future__ import annotations

import time

from brain.console import series_views

from tests.contract.test_console_api import auth

from . import test_console_api as _console_api

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client


#: TASK 112 B.5. **BUILT BY CALLING THE WRITER**, which is the rule, and here it
#: EXONERATED the reader rather than condemning it.
#:
#: This fixture used to hand-write `{"first_heard_anchor": …,
#: "speech_end_to_first_heard_ms": …, "chain": {"eos_to_first_heard_ms": …}}`,
#: and gx10-1's card plan read that as the reader's own invented spelling --
#: reasonably, since a hand-written fixture proves only that the fixture agrees
#: with the reader, and a census over the live table found 0 of 10,237 rows
#: carrying those keys. But the keys are REAL: `marks.py:465-466` writes both
#: unconditionally, `row_keys.py:1364-1365` declares them, and they are task 95
#: B.6's, landed 2026-09-25. The census read 0 because the field is younger than
#: the last voice turn -- Ryan's mic has been muted since 18:19Z on 09-25, so no
#: turn_marks row carrying `first_heard` has been written since B.6 went live.
#:
#: A "no writer" claim therefore comes from the WRITER'S SOURCE and never from a
#: row count, because a young field reads 0 exactly like an invented one. Asking
#: the writer is what settles it, and this fixture now asks it.
def _marks(store, *, anchor, ms, ts, second_pass_ms=None):
    """One `turn_marks` payload, from `build_turn_marks_row` itself.

    `ms` is the span from `anchor` to `first_heard`, which is what both
    first-sound series plot. For `speech_end` the writer fills the TRUE leg
    (`speech_end_to_first_heard_ms`); for `attach` it fills the chain's
    attach-anchored value and leaves the true leg None -- the ~1.4 s
    understatement task 95 B.6 exists to keep apart, and this fixture now
    reproduces it instead of asserting it by hand.
    """
    from brain.gateway_voice.marks import FIRST_HEARD, build_turn_marks_row

    row = build_turn_marks_row(
        {anchor: 0.0, FIRST_HEARD: float(ms) / 1000.0},
        session_id="reachy",
        socket_id="sock-1",
        run_id="run-1",
        now_monotonic=0.0,
        now_wall=_epoch_of(ts),
        stt_source=None if second_pass_ms is None else {
            "stt_source": "second_pass", "second_pass_ms": second_pass_ms,
        },
    )
    store.append("ledger", {"source": "gateway", "json": row}, writer="test")
    return row


def _epoch_of(ts: str) -> float:
    import datetime as _dt

    return _dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def test_every_point_carries_its_own_unit(seeded):
    _marks(seeded, anchor="speech_end", ms=2813.0, ts="2026-09-25T10:00:00.000Z")
    body = series_views.series(seeded, "first_sound.speech_end")
    assert body["points"], "precondition: the seeded row produced a point"
    for p in body["points"]:
        assert p["unit"] == "ms", "a point copied out of its response still says what it is"
        assert set(p) >= {"ts", "v", "unit"}
        assert p["ts"].endswith("Z")


def test_the_two_first_sound_series_are_separate_and_never_pooled(seeded):
    """RESULTS 95: the same field means different things on different rows, and
    the two differ by ~1.4 s. A pooled line would look like one quantity."""
    _marks(seeded, anchor="speech_end", ms=2813.0, ts="2026-09-25T10:00:00.000Z")
    _marks(seeded, anchor="attach", ms=1381.0, ts="2026-09-25T10:00:01.000Z")

    true_leg = series_views.series(seeded, "first_sound.speech_end")
    attach = series_views.series(seeded, "first_sound.attach")

    assert [p["v"] for p in true_leg["points"]] == [2813.0]
    assert [p["v"] for p in attach["points"]] == [1381.0]
    #: and each point says which anchor it is, so the two cannot be merged by
    #: accident downstream either.
    assert all(p["anchor"] == "speech_end" for p in true_leg["points"])
    assert all(p["anchor"] == "attach" for p in attach["points"])


def test_a_truncated_response_says_so_and_says_which_bound(seeded):
    """A chart that silently ends at a cap reads as 'nothing happened after
    this', which is a fact the response never had."""
    for i in range(12):
        _marks(seeded, anchor="speech_end", ms=100.0 + i,
               ts=f"2026-09-25T10:00:{i:02d}.000Z")

    #: 269 STEP 5: `n` HERE WAS THE PAGE and the ruling removes that
    #: reading rather than redefining it, so these read `returned`. The
    #: population is `total`, which an untruncated read knows and a
    #: truncated one does not -- asserted here because this arm is the one
    #: that drives both states.
    whole = series_views.series(seeded, "first_sound.speech_end", limit=100)
    assert whole["truncated"] is None and whole["returned"] == 12
    assert whole["total"] == 12 and whole["total_unknown"] is None

    cut = series_views.series(seeded, "first_sound.speech_end", limit=5)
    assert cut["returned"] == 5
    assert cut["truncated"] == "limit", "and WHICH bound, because the fix differs"
    assert cut["total"] is None, "a truncated read does not know the population"
    assert "limit" in cut["total_unknown"]


def test_points_are_oldest_first_so_a_chart_can_plot_them(seeded):
    for i in range(4):
        _marks(seeded, anchor="speech_end", ms=float(i),
               ts=f"2026-09-25T10:00:0{i}.000Z")
    body = series_views.series(seeded, "first_sound.speech_end")
    stamps = [p["ts"] for p in body["points"]]
    assert stamps == sorted(stamps)


def test_since_bounds_the_window(seeded):
    for i in range(6):
        _marks(seeded, anchor="speech_end", ms=float(i),
               ts=f"2026-09-25T10:00:0{i}.000Z")
    body = series_views.series(seeded, "first_sound.speech_end",
                               since="2026-09-25T10:00:03.000Z")
    assert [p["v"] for p in body["points"]] == [3.0, 4.0, 5.0]


def test_the_catalogue_names_every_series_with_its_unit_and_cap(seeded):
    """TASK 112 B.5: this was `..._its_unit_and_rate` and asserted a per-day
    RATE CONSTANT, which is gone.

    That constant was wrong three times over -- per-hour guesses 15 to 65x high,
    then a measured day used as the denominator of a reach it is not the
    denominator of, then my own halving of the run series to 23 when gx10-1
    measured 42 to 163 runs a day this week (median 128). No single number fits a
    bimodal day, so the catalogue publishes none and every response carries the
    window it actually scanned.
    """
    cat = series_views.catalogue()
    names = {s["name"] for s in cat["series"]}
    assert names == set(series_views.NAMES)
    for entry in cat["series"]:
        assert entry["unit"] and entry["what"]
        assert isinstance(entry["scan_cap"], int)
        assert "rows_per_day_measured" not in entry, (
            "a rate constant is what this route stopped publishing"
        )
    assert cat["max_bytes"] and cat["max_limit"]


def test_it_is_under_fifty_milliseconds_on_a_seeded_store(seeded):
    for i in range(200):
        _marks(seeded, anchor="speech_end", ms=float(i),
               ts=f"2026-09-25T10:{i // 60:02d}:{i % 60:02d}.000Z")
    series_views.series(seeded, "first_sound.speech_end")       # warm
    best = min(_timed(seeded) for _ in range(5))
    #: 313 KEPT A WALL CLOCK HERE, WITH ITS HEADROOM MEASURED. On gx10-2
    #: 2026-10-30 this reads 1.62 ms quiet and 5.67 ms under 24 concurrent
    #: memory-bandwidth hogs on a 20-core box -- 8.8x under the ceiling at a
    #: load no test suite produces -- and the `min` of five already takes the
    #: cleanest window, so contention cannot red it the way it red the crop
    #: budget. The number is a page's poll budget, not a cost ratio, and
    #: nothing to divide it by would mean anything.
    assert best < 50.0, f"series took {best:.1f} ms"


def _timed(store) -> float:
    t0 = time.monotonic()
    series_views.series(store, "first_sound.speech_end")
    return (time.monotonic() - t0) * 1000.0


def test_no_text_of_his_reaches_a_series(seeded):
    body = series_views.series(seeded, "first_sound.speech_end")
    assert "hello there" not in repr(body)


# ------------------------------------------------- the routes


def test_an_unknown_name_is_404_naming_what_exists(client):
    r = client.get("/api/series/not-a-series", headers=auth())
    assert r.status_code == 404
    blob = repr(r.json())
    assert "whitelist" in blob
    assert "first_sound.speech_end" in blob, "it says what DOES exist"


def test_the_catalogue_and_one_series_answer(client):
    assert client.get("/api/series", headers=auth()).status_code == 200
    r = client.get("/api/series/mood.valence", headers=auth())
    assert r.status_code == 200 and r.json()["unit"] == "ratio_-1_1"


def test_the_series_route_sheds_with_503_too(client, monkeypatch):
    from brain.console import api as apimod

    monkeypatch.setattr(apimod._overview_gate, "locked", lambda: True)
    r = client.get("/api/series/mood.valence", headers=auth())
    assert r.status_code == 503
    assert "retry_after_s" in repr(r.json())


def test_it_needs_the_token(client):
    assert client.get("/api/series/mood.valence").status_code in (401, 403)


def test_the_mood_keys_match_what_the_writer_actually_emits(seeded):
    """THE QUIETEST POSSIBLE FAILURE, and the reason this test exists.

    As first written these series read `valence` and `arousal`. The mood row's
    keys are `v` and `a` -- the long names are the internal state's, and
    `mind/mood.py:history_row` abbreviates them on the way to the ledger. The
    series returned an EMPTY CHART FOREVER and never errored: no exception, no
    log line, a clean 200 with `points: []`.

    So this does not check a string against a string. It builds a row from the
    writer itself and asserts the keys this module reads are in it -- if the
    writer renames them, this fails, which a comment would not have.
    """
    from mind.mood import history_row

    row = history_row({"valence": 0.4, "arousal": 0.6, "label": "curious",
                       "bored": 0.1, "drives": {}}, 1_790_000_000.0)
    assert series_views.MOOD_VALENCE_KEY in row, row.keys()
    assert series_views.MOOD_AROUSAL_KEY in row, row.keys()
    assert "valence" not in row and "arousal" not in row, (
        "if the writer ever emits the long names, this module should read "
        "those instead and this test is the place that says so")

    #: and end to end: a row shaped like the writer's produces points.
    seeded.append("ledger", {"source": "mood", "json": row}, writer="test")
    body = series_views.series(seeded, "mood.valence")
    assert [p["v"] for p in body["points"]] == [row[series_views.MOOD_VALENCE_KEY]]


# ==========================================================================
# TASK 112 B.5: the reader's keys ARE the writer's, asserted the mood way
# ==========================================================================


def test_the_first_sound_keys_match_what_the_writer_actually_emits():
    """The shape that made `mood.valence` the series that works, applied here.

    `test_the_mood_keys_match_what_the_writer_actually_emits` builds its row
    with `mood.history_row` and asserts the reader's key is IN it. This does the
    same with `build_turn_marks_row`, and it is the test whose absence let a
    row census be read as "the reader invented these keys" -- they are task 95
    B.6's, one day old, and unwritten since only because the mic has been muted.
    """
    from brain.gateway_voice.marks import FIRST_HEARD, build_turn_marks_row

    row = build_turn_marks_row(
        {"speech_end": 0.0, FIRST_HEARD: 2.813},
        session_id="reachy", socket_id="s", now_monotonic=0.0,
        now_wall=1_790_000_000.0,
    )
    assert "first_heard_anchor" in row, "the anchor key the series reads"
    assert "speech_end_to_first_heard_ms" in row, "the true leg the series plots"
    assert row["first_heard_anchor"] == "speech_end"
    assert row["speech_end_to_first_heard_ms"] == 2813.0


def test_a_writer_built_speech_end_row_produces_a_point(seeded):
    """End to end on the writer's own row: the join lands and the chart fills."""
    _marks(seeded, anchor="speech_end", ms=2813.0, ts="2026-09-25T10:00:00.000Z")

    body = series_views.series(seeded, "first_sound.speech_end")
    assert [p["v"] for p in body["points"]] == [2813.0]
    assert all(p["unit"] == "ms" for p in body["points"])


def test_the_LIVE_row_shape_is_where_the_two_readers_disagree(seeded):
    """**THE DISCRIMINATING ROW, and my first attempt at this test had none.**

    A reply row's winning anchor is `attach` (`_ANCHOR_ORDER`), and the mic
    socket's speech_end stamp reaches it as `speech_end_key`. So the live row is
    `anchor: attach` with `first_heard_anchor: speech_end` -- the two keys say
    DIFFERENT things -- and the true leg (2813 ms) and the chain's
    attach-anchored value (1400 ms) differ by the 1.4 s results 95 measured.

    The instructed repair was to read `anchor` and `chain.eos_to_first_heard_ms`.
    On a pure speech_end row both readers agree exactly, which is why my first
    version of this test passed under the repair and proved nothing. On THIS row
    the repair drops the reading off the true-leg series altogether -- live reply
    rows are attach-anchored, so that series would be permanently empty -- and
    files the understated 1400 on the attach chart instead. That is task 95 Part
    A's "zero usable readings out of the ones that looked populated", restored.
    """
    from brain.gateway_voice.marks import FIRST_HEARD, build_turn_marks_row

    row = build_turn_marks_row(
        {"attach": 0.0, FIRST_HEARD: 1.4},
        session_id="reachy", socket_id="s", run_id="r1",
        now_monotonic=0.0, now_wall=_epoch_of("2026-09-25T10:00:00.000Z"),
        speech_end_key="2026-09-25T09:59:58.587Z",
    )
    assert row["anchor"] == "attach", "precondition: the live winner"
    assert row["first_heard_anchor"] == "speech_end", "but the LEG is speech_end's"
    assert row["speech_end_to_first_heard_ms"] == 2813.0
    assert row["chain"]["eos_to_first_heard_ms"] == 1400.0, "1,413 ms apart"
    seeded.append("ledger", {"source": "gateway", "json": row}, writer="test")

    true_leg = series_views.series(seeded, "first_sound.speech_end")
    assert [p["v"] for p in true_leg["points"]] == [2813.0], (
        "the true leg is plotted from `first_heard_anchor`/"
        "`speech_end_to_first_heard_ms`; reading `anchor` instead loses this "
        "row entirely, because live reply rows are attach-anchored"
    )
    attach = series_views.series(seeded, "first_sound.attach")
    assert attach["points"] == [], (
        "and it is NOT also an attach reading -- one row, one series"
    )


def test_the_attach_row_never_reaches_the_TRUE_LEG_series(seeded):
    """**THE 1.4 SECONDS.** Both rows measure "to the robot's first sound" and
    they are not the same quantity: results 95 measured the attach-anchored span
    understating by ~1.4 s. So the attach row must not appear on the
    speech_end series, and re-pointing that series at `chain.eos_to_first_heard_ms`
    -- which is what a row census suggested -- would have put exactly this
    understatement on the chart labelled as the true leg.
    """
    _marks(seeded, anchor="attach", ms=1400.0, ts="2026-09-25T10:00:00.000Z")

    true_leg = series_views.series(seeded, "first_sound.speech_end")
    attach = series_views.series(seeded, "first_sound.attach")
    assert true_leg["points"] == [], "an attach row is not a true-leg reading"
    assert [p["v"] for p in attach["points"]] == [1400.0]


# ==========================================================================
# TASK 112 B.5: one point per RUN, not per run ROW
# ==========================================================================


def _run_rows(store, *, run_id, ttft, total):
    """A run's TRANSITIONS, as the engine writes them: `ttft_ms` rides both.

    `turn/engine.py:3273` sets `run.ttft_ms` at the first token and then
    `_append_run_row(run, STREAMING)`; the FINAL row carries the same field off
    the same object. Two rows, one measurement.
    """
    #: `runs.ts` is the STORE's column, not the caller's, so it is not passed.
    for state in ("STREAMING", "FINAL"):
        store.append("runs", {"run_id": run_id, "session_id": "reachy",
                              "state": state, "ttft_ms": ttft,
                              "total_ms": total}, writer="test")


def test_a_run_is_ONE_point_however_many_rows_it_wrote(seeded):
    """**THIS PLOTTED EVERY RUN TWICE**, so the line had twice the density it
    looked like and the catalogue's per-day rate counted rows."""
    #: 3821.0 rather than 410.0: the `seeded` fixture already holds a run at
    #: 410, and a count that includes it measures the fixture, not the dedupe.
    _run_rows(seeded, run_id="r-b5", ttft=3821.0, total=1900.0)

    ttft = series_views.series(seeded, "run.ttft_ms")
    mine = [p["v"] for p in ttft["points"] if p["v"] == 3821.0]
    assert mine == [3821.0], f"one point per run, got {mine}"


def test_two_runs_are_two_points(seeded):
    """The dedupe is by `run_id` and not a blanket unique-by-value."""
    _run_rows(seeded, run_id="r-b5-one", ttft=3821.0, total=1900.0)
    _run_rows(seeded, run_id="r-b5-two", ttft=3821.0, total=1900.0)

    ttft = series_views.series(seeded, "run.ttft_ms")
    assert len([p for p in ttft["points"] if p["v"] == 3821.0]) == 2, (
        "two runs with the same TTFT are two readings, not one"
    )


# ==========================================================================
# TASK 112 B.5 group 3: the reach is MEASURED, not computed from a rate
# ==========================================================================


def test_a_response_says_the_window_it_actually_scanned(seeded):
    """The contract said reach = `scan / per_day` and got ~88 days, about 100x
    too long: `scan` caps the rows READ (every row on the source) while
    `per_day` counts only the rows this series gets a point from."""
    _marks(seeded, anchor="speech_end", ms=2813.0, ts="2026-09-25T10:00:00.000Z")

    body = series_views.series(seeded, "first_sound.speech_end")
    assert body["scanned_from"] is not None
    assert body["scanned_span_h"] is not None
    assert body["scanned_span_h"] >= 0.0


def test_the_span_is_the_scanned_rows_own_and_not_the_points(seeded):
    """**THE DISCRIMINATING CASE.** A busier event on the same source is what
    makes the two differ: the span must cover the rows READ, including the ones
    no point came from, because those are what the cap is spent on.
    """
    #: One point-bearing row, old.
    _marks(seeded, anchor="speech_end", ms=2813.0, ts="2026-09-20T10:00:00.000Z")
    #: And rows on the SAME source that this series gets nothing from -- which is
    #: what `body.pose` is to `turn_marks` on the live store, twelve to one.
    for _ in range(20):
        seeded.append("ledger", {"source": "gateway",
                                 "json": {"event": "body.pose", "moving": True}},
                      writer="test")

    body = series_views.series(seeded, "first_sound.speech_end")
    assert body["returned"] == 1, "one point"  # 269 step 5: `n` was the page
    #: TASK 112 B.6 CHANGED WHAT THIS ASSERTS, and the change is the point. It
    #: used to be `scanned_rows >= 21` -- the scan paid for every row on the
    #: source, which is why the old reach arithmetic was 100x out. The predicate
    #: is now applied BEFORE the cap, so the 20 `body.pose` rows are never read
    #: and the scan pays for the rows the series actually uses.
    assert body["scanned_rows"] == 1, (
        "the filter is before the cap now: the pose rows are not scanned"
    )
    #: And the window is reported over those scanned rows, not over the points.
    #: A test cannot make the span large -- `ledger.ts` is the STORE's column, so
    #: every row here is stamped now and the span is ~0 -- so what is asserted is
    #: that the field is MEASURED and present. The live discrimination is the
    #: 12:1 ratio of `body.pose` to `turn_marks` on source `gateway`.
    assert body["scanned_span_h"] is not None, (
        "a scan that read rows has a window, and a response that cannot say it "
        "is what let the reach be computed from the wrong rate"
    )
    assert body["scanned_from"] is not None


def test_nothing_scanned_says_nothing_rather_than_zero(seeded, monkeypatch):
    """An unreadable source has no window, and 0.0 hours would be a reading."""
    def refuse(table, **kw):
        raise RuntimeError("no such table")

    monkeypatch.setattr(seeded, "query", refuse)
    body = series_views.series(seeded, "first_sound.speech_end")
    assert body["scanned_from"] is None
    assert body["scanned_span_h"] is None


def test_a_response_at_EXACTLY_the_cap_is_not_truncated(seeded, monkeypatch):
    """**A COMPLETE ANSWER REPORTED AS TRUNCATED.** The guard was
    `scanned >= cap`, which is true when the source holds exactly the cap and
    nothing older exists -- so the response was complete and said it was not.

    Each reader now asks for `cap + 1`; getting that extra row is the only proof
    an older one exists. Here the source holds exactly the cap, so it does not
    come back and `truncated` stays None.
    """
    cap = series_views.DEFAULT_SCAN
    rows = [{"id": i, "ts": "2026-09-25T10:00:00.000Z", "source": "gateway",
             "json": {"event": "body.pose"}} for i in range(cap)]
    real = seeded.query

    def query(table, **kw):
        if table == "ledger":
            return rows[: kw.get("limit", len(rows))]
        return real(table, **kw)

    monkeypatch.setattr(seeded, "query", query)
    body = series_views.series(seeded, "first_sound.speech_end")
    assert body["scanned_rows"] == cap
    assert body["truncated"] is None, (
        "exactly the cap with nothing older is a COMPLETE response"
    )


def test_one_row_past_the_cap_IS_truncated(seeded, monkeypatch):
    """And the discriminating case: the extra row comes back, so an older row
    exists and the response says so."""
    cap = series_views.DEFAULT_SCAN
    rows = [{"id": i, "ts": "2026-09-25T10:00:00.000Z", "source": "gateway",
             "json": {"event": "body.pose"}} for i in range(cap + 1)]
    real = seeded.query

    def query(table, **kw):
        if table == "ledger":
            return rows[: kw.get("limit", len(rows))]
        return real(table, **kw)

    monkeypatch.setattr(seeded, "query", query)
    body = series_views.series(seeded, "first_sound.speech_end")
    assert body["truncated"] == "scan"


# ==========================================================================
# BRIEF 649 SLICE 6 (the plan's 7.7): seven more series, and a window that is
# validated. The clock of every arm below is the store's own, moved by hand
# (`test_console_rest.StoreClock`), and every day is derived from it.
# ==========================================================================

#: The seven, transcribed. The head gap the plan also asked for is not one,
#: and `test_no_series_is_drawn_from_a_value_no_row_keeps` holds why.
SLICE_6_SERIES = ("drive.social", "drive.restless", "drive.competence",
                  "rest.depth", "rest.need", "replies.heard", "replies.attempted")

#: A reply's words, as the fixtures write them. No series carries them.
REPLY_TEXT = "the reply it spoke aloud"


def _midday() -> float:
    """The middle of the UTC day the clock is in, so no arm that counts a UTC
    day stands near its edge whenever it runs. Arithmetic, and no date."""
    return time.time() // 86400 * 86400 + 12 * 3600.0


def _replies(store, clock, at, outcomes, *, session="reachy", start=100):
    """Assistant turns stamped at `at` by the store, one per outcome."""
    clock.set(at)
    for i, outcome in enumerate(outcomes):
        store.append("turns", {"session_id": session, "turn_seq": start + i,
                               "role": "assistant", "text": REPLY_TEXT,
                               "speech_outcome": outcome}, writer="test-649")


def _day_of(at: float) -> str:
    import datetime as _dt

    return _dt.datetime.fromtimestamp(at, _dt.UTC).date().isoformat()


def test_the_new_series_are_declared_like_the_thirteen_before_them():
    """Eleven at slice 5, then 662's text_to_voice and 667's commit_to_submit.
    An unknown name is still refused, every one has a unit, a sentence and
    a scan cap no larger than the ledger's, and the catalogue names them."""
    from mind.drives import DRIVES

    assert set(SLICE_6_SERIES) <= set(series_views.NAMES)
    assert len(series_views.NAMES) == 13 + len(SLICE_6_SERIES)
    assert {f"drive.{name}" for name in DRIVES} == {
        n for n in series_views.NAMES if n.startswith("drive.")}
    listed = {s["name"]: s for s in series_views.catalogue()["series"]}
    for name in SLICE_6_SERIES:
        spec = series_views.SERIES[name]
        assert spec["unit"] and len(spec["what"]) > 20, name
        assert 0 < spec["scan"] <= series_views.DEFAULT_SCAN, name
        assert callable(spec["rows"]) and callable(spec["extract"]), name
        assert listed[name]["scan_cap"] == spec["scan"] and listed[name]["unit"] == spec["unit"]
    for name in ("replies.heard", "replies.attempted"):
        spec = series_views.SERIES[name]
        assert spec["scoped"] is True and callable(spec["fold"])
        assert spec["scan"] == series_views.REPLY_SCAN < series_views.DEFAULT_SCAN
        assert spec["unit"] == "count_per_day" and spec["fields"] == {"day": "utc"}
    #: Nothing else is scoped or folded: the thirteen read as they always have.
    for name in set(series_views.NAMES) - {"replies.heard", "replies.attempted"}:
        assert not series_views.SERIES[name].get("scoped"), name
        assert not series_views.SERIES[name].get("fold"), name
    try:
        series_views.series(None, "head.gap_deg")
    except KeyError:
        pass
    else:
        raise AssertionError("an unknown series name was served")


def test_no_series_is_drawn_from_a_value_no_row_keeps():
    """THE HEAD GAP IS NOT A SERIES. The plan asked for sent against measured
    over time; the measured head is on `state.body_pose` alone (overwritten by
    every pose frame), and the `body.pose` LEDGER row, the only history, is
    built without it. Held to the writer: its row carries the yaw it was sent
    to and no measured key."""
    from pathlib import Path

    from brain import row_keys

    assert not [n for n in series_views.NAMES if "head" in n or "gap" in n or "pose" in n]
    source = (Path(__file__).resolve().parents[2]
              / "brain/src/brain/body/telemetry.py").read_text(encoding="utf-8")
    edge = source.split("EVENT: BODY_POSE_EVENT,", 1)[1].split("})", 1)[0]
    assert "POSE_YAW_DEG: row[POSE_YAW_DEG]," in edge
    assert "MEASURED" not in edge, "the pose edge row carries the measured head now"
    assert row_keys.POSE_MEASURED_YAW_DEG in row_keys.BODY_POSE_WRITES


def test_the_new_series_read_what_their_writers_write(seeded, monkeypatch):
    """THE QUIETEST FAILURE, AGAIN: a key spelled wrong is an empty chart for
    ever. The mood row is built by `mood.history_row` and the rest row is in
    the keys `RestWatcher._write_row` writes (held to that writer in
    `test_console_rest.py`); each produces exactly its one point."""
    from brain.body import rest_watch
    from brain.row_keys import BODY_REST_EVENT
    from mind.drives import DRIVES

    from mind import mood

    from .test_console_rest import _rest_row

    now = time.time()
    levels = {"social": 0.31, "restless": 0.62, "competence": 0.05}
    assert set(levels) == set(DRIVES)
    row = mood.history_row({"valence": 0.1, "arousal": 0.2, "drives": levels}, now - 60.0)
    assert row["event"] == series_views.MOOD_HISTORY_EVENT
    assert row[series_views.MOOD_DRIVES_KEY] == levels
    assert series_views.MOOD_SOURCE == mood.LEDGER_SOURCE
    seeded.append("ledger", {"source": mood.LEDGER_SOURCE, "json": row}, writer="test")
    #: A row of another event on the same source is not a point.
    seeded.append("ledger", {"source": mood.LEDGER_SOURCE, "json": {
        "event": "mood.exchange", "drives": {"social": 0.99}}}, writer="test")
    for name in DRIVES:
        body = series_views.series(seeded, f"drive.{name}")
        assert [p["v"] for p in body["points"]] == [levels[name]], name
        assert body["points"][0]["unit"] == body["unit"] == "ratio_0_1"
        assert body["truncated"] is None and body["total"] == 1
        assert "session" not in body, "a ledger series was handed a session"

    assert series_views.REST_SOURCE == rest_watch.LEDGER_SOURCE
    rest = _rest_row(0, now, resting=True, sleep=0.6, need=0.3)["json"]
    assert rest["event"] == BODY_REST_EVENT
    assert set(series_views.REST_FIELDS.values()) <= set(rest)
    seeded.append("ledger", {"source": rest_watch.LEDGER_SOURCE, "json": rest}, writer="test")
    assert [p["v"] for p in series_views.series(seeded, "rest.depth")["points"]] == [
        rest["depth"]]
    assert [p["v"] for p in series_views.series(seeded, "rest.need")["points"]] == [0.3]

    #: A STORE THAT CANNOT TAKE THE EVENT PREDICATE answers every row of the
    #: source (`_event_rows`' fallback), and each series still takes only its
    #: own event's rows: the other mood row is not a need's point, and a
    #: gateway row of another event is not a depth.
    seeded.append("ledger", {"source": rest_watch.LEDGER_SOURCE, "json": {
        "event": "body.pose", "depth": 0.77, "need": 0.77}}, writer="test")
    real = seeded.query

    def no_predicate(table, **kw):
        if series_views.EVENT_KEY in (kw.get("where") or {}):
            raise RuntimeError("no such column: event")
        return real(table, **kw)

    monkeypatch.setattr(seeded, "query", no_predicate)
    assert [p["v"] for p in series_views.series(seeded, "drive.social")["points"]] == [
        levels["social"]]
    assert [p["v"] for p in series_views.series(seeded, "rest.depth")["points"]] == [
        rest["depth"]]


def test_the_new_series_are_empty_and_say_so_on_an_empty_store(store):
    for name in SLICE_6_SERIES:
        body = series_views.series(store, name, session="reachy")
        assert body["points"] == [] and body["returned"] == 0 and body["total"] == 0, name
        assert body["truncated"] is None and body["scanned_from"] is None, name
        assert body["cap"]["value"] == series_views.SERIES[name]["scan"], name


def test_replies_a_day_are_the_conversations_and_count_as_the_map_does(seeded, monkeypatch):
    """ONE RULE FOR "HEARD" (`mind_views.reply_counts`): the chart's newest day
    is the figure `/api/overview` serves the map for today, a day with no
    reply inside the scan is a zero, and another session's replies are not
    the conversation's."""
    from brain.console import overview_views

    from .test_console_rest import StoreClock

    noon = _midday()
    clock = StoreClock(monkeypatch, noon)
    _replies(seeded, clock, noon - 2 * 86400, ("spoken", "spoken", "silent"), start=100)
    _replies(seeded, clock, noon - 600, ("cut", "spoken", "cancelled", None), start=200)
    _replies(seeded, clock, noon - 300, ("spoken",) * 5, session="bench-7", start=1)
    clock.set(noon)

    heard = series_views.series(seeded, "replies.heard", session="reachy")
    tried = series_views.series(seeded, "replies.attempted", session="reachy")
    days = [_day_of(noon - 2 * 86400), _day_of(noon - 86400), _day_of(noon)]
    assert [p["ts"][:10] for p in heard["points"]] == days
    assert [p["v"] for p in heard["points"]] == [2, 0, 2]
    assert [p["v"] for p in tried["points"]] == [2, 0, 3]
    assert all(p["unit"] == "count_per_day" and p["day"] == "utc" for p in heard["points"])
    assert heard["session"] == "reachy" and heard["truncated"] is None
    #: The scan counted the TURNS it read, not the days it made of them.
    assert heard["scanned_rows"] == 8 and heard["cap"]["scanned"] == 8
    poll = overview_views.overview(seeded, now=noon, conversation="reachy")["act"]
    assert (poll["replies_heard"], poll["replies_attempted"]) == (
        heard["points"][-1]["v"], tried["points"][-1]["v"])
    #: Unscoped (a script, a test), every session's replies are counted.
    assert series_views.series(seeded, "replies.heard")["points"][-1]["v"] == 7
    #: A window is a window of days, and no reply's words are on a point.
    recent = series_views.series(seeded, "replies.heard", session="reachy",
                                 since=days[1] + "T00:00:00Z")
    assert [p["ts"][:10] for p in recent["points"]] == days[1:]
    assert REPLY_TEXT not in repr(heard) and REPLY_TEXT not in repr(tried)


def test_a_capped_replies_scan_drops_the_day_it_stopped_inside(seeded, monkeypatch):
    """THE SCAN'S CAP FALLS INSIDE A DAY, so that day's count is a floor, and
    a floor drawn as a point reads as a quiet day. It is dropped, and the
    response says the scan stopped it. At exactly the cap nothing is dropped."""
    from .test_console_rest import StoreClock

    noon = _midday()
    clock = StoreClock(monkeypatch, noon)
    _replies(seeded, clock, noon - 86400, ("spoken",) * 3, session="s6", start=1)
    _replies(seeded, clock, noon - 60, ("spoken",) * 2, session="s6", start=10)
    clock.set(noon)
    for name in ("replies.heard", "replies.attempted"):
        monkeypatch.setitem(series_views.SERIES[name], "scan", 3)
    cut = series_views.series(seeded, "replies.heard", session="s6")
    assert cut["truncated"] == "scan" and cut["total"] is None
    assert [(p["ts"][:10], p["v"]) for p in cut["points"]] == [(_day_of(noon), 2)]
    assert cut["scanned_rows"] == 4, "the row past the cap is the proof, and is counted"

    for name in ("replies.heard", "replies.attempted"):
        monkeypatch.setitem(series_views.SERIES[name], "scan", 5)
    whole = series_views.series(seeded, "replies.heard", session="s6")
    assert whole["truncated"] is None
    assert [p["v"] for p in whole["points"]] == [3, 2]


def test_since_is_refused_when_it_is_not_a_time(seeded, monkeypatch):
    """`since` WAS DROPPED WHEN IT WOULD NOT PARSE, and the whole window was
    served as if it had been asked for. It is a 400 now, raised before the
    store is touched; no `since` at all is still the whole window."""
    from brain.console.errors import ConsoleError

    assert series_views.window_floor(None) is None
    assert series_views.window_floor("") is None
    assert series_views.window_floor("2026-01-31T00:00:00Z") is not None

    def touched(*a, **k):
        raise AssertionError("the store was read for a window that is not a time")

    monkeypatch.setattr(seeded, "query", touched)
    for bad in ("last tuesday", "0", "2026-13-45", "T", " "):
        for name in ("rest.need", "mood.valence", "replies.heard"):
            try:
                series_views.series(seeded, name, since=bad)
            except ConsoleError as refused:
                assert refused.status == 400, (bad, refused.status)
                assert "since" in refused.detail, refused.detail
            else:
                raise AssertionError(f"since={bad!r} was served")


def test_the_route_refuses_a_bad_window_before_the_gate_and_the_store(client, monkeypatch):
    from brain.console import api as apimod

    monkeypatch.setattr(apimod._overview_gate, "locked", lambda: True)
    got = client.get("/api/series/rest.need?since=yesterday", headers=auth())
    assert got.status_code == 400, got.json()
    assert got.json()["error"]["code"] == 400 and "since" in got.json()["error"]["message"]
    #: The row cap keeps its own refusal (this route's 422), and a good
    #: request still sheds while the gate is held.
    assert client.get("/api/series/drive.social?limit=0", headers=auth()).status_code == 422
    assert client.get("/api/series/drive.social?limit=2001", headers=auth()).status_code == 422
    assert client.get("/api/series/drive.social", headers=auth()).status_code == 503
    #: A name that is not on the list is 404 naming what is, the gap among them.
    got = client.get("/api/series/head.gap_deg", headers=auth())
    assert got.status_code == 404
    assert set(got.json()["error"]["detail"]["series"]) == set(series_views.NAMES)


def test_the_route_serves_each_new_series_and_names_the_conversation(client, monkeypatch):
    """The session a `scoped` series reads is the one the console was mounted
    with (`test_console_api.CONVERSATION_SESSION`), handed in by the route and
    never a parameter of the request."""
    from .test_console_api import CONVERSATION_SESSION

    for name in SLICE_6_SERIES:
        got = client.get(f"/api/series/{name}?limit=10", headers=auth())
        assert got.status_code == 200, (name, got.json())
        assert got.json()["name"] == name and got.json()["limit"] == 10
    body = client.get("/api/series/replies.heard?session=bench-7", headers=auth()).json()
    assert body["session"] == CONVERSATION_SESSION
    assert "session" not in client.get("/api/series/rest.depth", headers=auth()).json()
