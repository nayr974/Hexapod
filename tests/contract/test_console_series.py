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


def _marks(store, *, anchor, ms, ts, second_pass_ms=None):
    store.append("ledger", {
        "source": "gateway",
        "json": {"event": "turn_marks", "anchor_ts": ts,
                 "first_heard_anchor": anchor,
                 "speech_end_to_first_heard_ms": ms if anchor == "speech_end" else None,
                 "chain": {"eos_to_first_heard_ms": ms if anchor == "attach" else None},
                 "second_pass_ms": second_pass_ms},
    }, writer="test")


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

    whole = series_views.series(seeded, "first_sound.speech_end", limit=100)
    assert whole["truncated"] is None and whole["n"] == 12

    cut = series_views.series(seeded, "first_sound.speech_end", limit=5)
    assert cut["n"] == 5
    assert cut["truncated"] == "limit", "and WHICH bound, because the fix differs"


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


def test_the_catalogue_names_every_series_with_its_unit_and_rate(seeded):
    cat = series_views.catalogue()
    names = {s["name"] for s in cat["series"]}
    assert names == set(series_views.NAMES)
    for entry in cat["series"]:
        assert entry["unit"] and entry["what"]
        assert isinstance(entry["rows_per_day_measured"], int)
    assert cat["max_bytes"] and cat["max_limit"]


def test_it_is_under_fifty_milliseconds_on_a_seeded_store(seeded):
    for i in range(200):
        _marks(seeded, anchor="speech_end", ms=float(i),
               ts=f"2026-09-25T10:{i // 60:02d}:{i % 60:02d}.000Z")
    series_views.series(seeded, "first_sound.speech_end")       # warm
    best = min(_timed(seeded) for _ in range(5))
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
