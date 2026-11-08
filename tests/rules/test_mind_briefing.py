"""The briefing summary's rules: a fresh cache, or "no news today".

`docs/rules/mind-faculties.md` s21 (`briefing-summarize.py`) and s20's News
row, with `REWRITE-PLAN.md` 6.4's correction D10 as the thing under test:

> **"Briefing summarize writes 'no news today' when there is no fresh cache."**
> Today a missing cache exits 1 with no write, a stale cache is used as-is, and
> only a model failure writes a sentinel.

Three branches, three written outcomes, and the point of every test here is
that *something is written* in each: an absent briefing is a fact in the store,
not a job that exited 1 and left yesterday's file in place.

No socket, no clock, no model: the cache is a `state` row written by hand in
the shape `brain/integrations/briefing.py` writes it (asserted against that
module's own key), and the gateway is a stub with the pool's signature.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.integrations import briefing as briefing_integration
from brain.store import Store
from mind.common import read_state
from mind.nightly import Digest as Context
from mind.nightly import GatewayHeld

from mind import briefing as briefing_engine
from mind import music as music_engine
from mind import nightly as nightly_mod

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 6)
#: The window's own instant: 01:45 of the morning after the target date.
NOW = _dt.datetime(2026, 9, 7, 1, 45, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def utc(seconds_before: float) -> str:
    return (
        _dt.datetime.fromtimestamp(NOW - seconds_before, _dt.UTC)
        .isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def cache_row(store, *, age_s: float = 3600.0, items: int = 6, stamp: bool = True) -> None:
    """A cache in the shape the fetch job writes (its own key, its own fields)."""
    record: dict[str, Any] = {
        "sources": [{"source": "https://feed.example", "ok": True, "items": items}],
        "items": [{"title": f"Headline {i}", "source": "https://feed.example"}
                  for i in range(items)],
        "ok": 1,
    }
    if stamp:
        record["fetched_at"] = utc(age_s)
    store.set("state", briefing_integration.CACHE_KEY, {"json": record},
              writer="brain.integrations")


class Gateway:
    """The pool's gateway handle, stubbed (`mind/nightly.py`, `GatewayProxy`)."""

    def __init__(self, reply: Any = "") -> None:
        self.reply = reply
        self.calls: list[dict] = []

    def complete(self, messages, **kwargs) -> str:
        self.calls.append({"messages": messages, **kwargs})
        if isinstance(self.reply, Exception):
            raise self.reply
        return str(self.reply)


SUMMARY = (
    "The day's news was mostly about the storm and the transit strike.\n\n"
    "## Highlights\n\n"
    "The storm crossed the island overnight.\n\n"
    "Transit talks resumed."
)


def ctx(gateway: Any = None, **kw) -> Context:
    return Context(target_date=DAY, gateway=gateway, **kw)


def ledger_rows(store) -> list[dict]:
    rows = store.query("ledger", where={"source": briefing_engine.LEDGER_SOURCE},
                       order="id asc")
    return [r["json"] for r in rows if r["json"].get("event") == "briefing_summary"]


# ==========================================================================
# 1. The cache this faculty reads is the one the fetch job writes
# ==========================================================================


def test_the_faculty_reads_the_key_the_fetch_job_writes():
    """One row, two modules, one name. The brief: the fetch writes
    `state.briefing.cache`; this is the assertion that keeps them equal."""
    assert briefing_engine.CACHE_STATE == briefing_integration.CACHE_KEY == "briefing.cache"


def test_an_empty_store_is_an_empty_cache(store):
    assert briefing_engine.cache(store) == {}
    assert briefing_engine.fresh({}, NOW) is False


# ==========================================================================
# 2. Freshness [new design; the derivation is the module docstring's]
# ==========================================================================


def test_the_freshness_window_is_two_fetch_cadences():
    """`FETCH_CRON` is `17 */3 * * *`, so the newest cache the 01:45 window can
    see is the 23:17 one. One cadence would call a normal night stale; two
    means a whole fetch produced nothing."""
    assert briefing_engine.FRESH_S == 6 * 3600.0
    assert briefing_integration.FETCH_CRON == "17 */3 * * *"


@pytest.mark.parametrize(
    ("age_s", "expected"),
    [
        (0.0, True),
        (2.5 * 3600, True),                      # the 23:17 fetch, seen at 01:45
        (briefing_engine.FRESH_S, True),         # the boundary is inclusive
        (briefing_engine.FRESH_S + 1, False),
        (26 * 3600, False),                      # the `after:` guard's bound
    ],
)
def test_freshness_is_the_age_of_fetched_at(store, age_s, expected):
    cache_row(store, age_s=age_s)
    assert briefing_engine.fresh(briefing_engine.cache(store), NOW) is expected


def test_a_cache_with_no_stamp_or_no_items_is_not_fresh(store):
    cache_row(store, stamp=False)
    assert briefing_engine.fresh(briefing_engine.cache(store), NOW) is False
    cache_row(store, items=0)
    assert briefing_engine.fresh(briefing_engine.cache(store), NOW) is False


def test_the_freshness_window_is_a_knob(store, monkeypatch):
    cache_row(store, age_s=10 * 3600)
    monkeypatch.setenv(briefing_engine.FRESH_ENV, str(12 * 3600))
    out = briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    assert out["status"] == "summarised"


# ==========================================================================
# 3. The three branches [D10, and s21's sentinel]
# ==========================================================================


def test_a_fresh_cache_is_summarised_on_the_gateway(store):
    cache_row(store, age_s=2.5 * 3600)
    gateway = Gateway(SUMMARY)
    out = briefing_engine.nightly(store, ctx(gateway), DAY, now=NOW)

    assert out["ok"] is True and out["status"] == "summarised"
    assert out["items"] == 6
    row = read_state(store, briefing_engine.BRIEFING_STATE)
    assert row["today"] == SUMMARY and row["date"] == "2026-09-06"
    assert row["status"] == "summarised"
    # s21: "timeout 60".
    assert gateway.calls[0]["deadline_s"] == briefing_engine.MODEL_TIMEOUT_S == 60.0


@pytest.mark.parametrize(
    ("setup", "why"),
    [
        ({}, "no cache"),
        ({"age_s": 7 * 3600}, "stale"),
        ({"items": 0}, "no items"),
        ({"stamp": False}, "no fetched_at"),
    ],
)
def test_without_a_fresh_cache_the_line_is_no_news_today(store, setup, why):
    """D10, and 6.4's own words: "writes 'no news today' otherwise"."""
    if setup:
        cache_row(store, **setup)
    gateway = Gateway(SUMMARY)
    out = briefing_engine.nightly(store, ctx(gateway), DAY, now=NOW)

    assert out["status"] == "no news"
    assert gateway.calls == [], "no cache, no call: the model is not asked to invent news"
    row = read_state(store, briefing_engine.BRIEFING_STATE)
    assert row["today"] == briefing_engine.NO_NEWS == "no news today"
    assert why in row["why"]


def test_a_stale_cache_is_not_summarised_as_if_it_were_today(store):
    """The reason the stale branch exists at all: s21 "uses a stale cache
    as-is", which puts yesterday's headlines into today's memory under today's
    date, in the robot's own voice."""
    cache_row(store, age_s=30 * 3600)
    out = briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    assert out["status"] == "no news"
    assert "Headline" not in read_state(store, briefing_engine.BRIEFING_STATE)["today"]


def test_a_failed_call_writes_s21s_sentinel_and_records_health_false(store):
    """s21, verbatim: "on failure writes a sentinel 'digest model unavailable'
    and records health `briefing_digest` false". Written rather than silent
    because "silence is exactly what hid the system-cron keychain bug"."""
    cache_row(store)
    out = briefing_engine.nightly(store, ctx(Gateway(RuntimeError("engine down"))), DAY,
                                  now=NOW)

    assert out["ok"] is False and out["status"] == "unavailable"
    row = read_state(store, briefing_engine.BRIEFING_STATE)
    assert row["today"] == briefing_engine.SENTINEL == "digest model unavailable"
    assert "engine down" in row["why"]
    assert ledger_rows(store)[-1][briefing_engine.HEALTH_KEY] is False


def test_a_held_call_is_the_yield_rule_and_not_a_crash(store):
    """6.1's yield rule reaches a window faculty as `GatewayHeld`
    (`mind/nightly.py`). It is an outcome, recorded, not an exception out."""
    cache_row(store)
    out = briefing_engine.nightly(store, ctx(Gateway(GatewayHeld("the robot is speaking"))),
                                  DAY, now=NOW)
    assert out["status"] == "unavailable" and out["why"] == "held"


def test_no_gateway_is_the_deterministic_night(store):
    cache_row(store)
    out = briefing_engine.nightly(store, ctx(None), DAY, now=NOW)
    assert out["status"] == "unavailable" and out["why"] == "no gateway"


# ==========================================================================
# 4. The digest's News row [s20]
# ==========================================================================


def test_the_news_row_is_the_first_three_lines(store):
    """s20: "News (first 3 lines of `briefing/today.md`, last 800 chars)"."""
    cache_row(store)
    briefing_engine.nightly(
        store, ctx(Gateway("\n".join(f"line {i}" for i in range(6)))), DAY, now=NOW
    )
    rows = read_state(store, music_engine.DAILY_DIGEST_STATE)["rows"]["news"]
    assert rows == ["line 0", "line 1", "line 2"]


def test_the_news_row_sees_only_the_last_800_characters(store):
    """The other half of s20's rule: a summary longer than 800 characters is
    read from its end, so the digest never carries a whole briefing."""
    cache_row(store)
    briefing_engine.nightly(store, ctx(Gateway("the top\n" + "filler\n" * 200)), DAY,
                            now=NOW)
    rows = read_state(store, music_engine.DAILY_DIGEST_STATE)["rows"]["news"]
    assert len(rows) == 3
    assert "the top" not in rows
    assert rows[1:] == ["filler", "filler"]


def test_no_news_today_reaches_the_digest_row(store):
    briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    digest = read_state(store, music_engine.DAILY_DIGEST_STATE)
    assert digest["date"] == "2026-09-06"
    assert digest["rows"]["news"] == [briefing_engine.NO_NEWS]


def test_the_faculty_leaves_the_other_digest_rows_alone(store):
    from mind import becoming

    cache_row(store)
    becoming.nightly_daily_digest(store, None, DAY)
    before = read_state(store, music_engine.DAILY_DIGEST_STATE)
    briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    after = read_state(store, music_engine.DAILY_DIGEST_STATE)
    assert after["rows"]["news"] != before["rows"]["news"]
    for row in ("around", "mood", "music", "objects"):
        assert after["rows"][row] == before["rows"][row]


def test_becomings_news_reader_reads_this_faculty_s_field(store):
    """Part B's `_news_lines` reads `state.mind.briefing.today`; this is the
    handshake between the two, asserted rather than assumed."""
    from mind import becoming

    cache_row(store)
    briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    #: BRIEF 411 (3): the row is the stories' titles, not the opener's line.
    assert becoming._news_lines(store) == ["The storm crossed the island overnight.",
                                           "Transit talks resumed."]
    assert becoming._news_lines(store, DAY.isoformat()) == becoming._news_lines(store)
    assert becoming._news_lines(store, "2026-09-05") == [], "another day's briefing"


# ==========================================================================
# 5. The prompt and its input [s21 Input, Digest]
# ==========================================================================


def test_EVERY_cached_headline_survives_and_the_dedupe_stays(store):
    """**THE CAP IS GONE** (task 216; Ryan, RYAN-DECISIONS 91: *"We decided on
    top 5 from each source, no 30 story cap was mentioned. Remove the cap."*).

    This arm was `test_items_are_capped_at_thirty_and_deduped` and asserted
    `len(rows) == ITEM_LIMIT == 30`, citing s21's "items with score > 0, top
    30". There was no top: the port carries no score, so the cap fell on an
    UNRANKED list in source order and kept the first six feeds of eighteen --
    the news ones. The dedupe was the only part of s21's rule that survived
    the port, and it is the only part asserted here now.

    The 41 distinct titles matter: under the old cap this fixture returned 30,
    so the arm reds on the pre-fix code by its own count rather than by a
    missing name.
    """
    record = {"fetched_at": utc(60), "items":
              [{"title": "Same story"} for _ in range(5)]
              + [{"title": f"Story {i}"} for i in range(40)]}
    rows = briefing_engine.items(record)
    assert len(rows) == 41, "a cap is back: 40 distinct stories plus the deduped one"
    assert not hasattr(briefing_engine, "ITEM_LIMIT"), (
        "the constant is back; a cap in list order is the defect itself")
    assert rows[0]["title"] == "Same story"
    assert [r["title"] for r in rows].count("Same story") == 1


def test_a_headline_is_truncated_and_a_blank_one_dropped():
    record = {"items": [{"title": ""}, {"title": "  "}, {"title": "t" * 400}]}
    rows = briefing_engine.items(record)
    assert len(rows) == 1 and len(rows[0]["title"]) == briefing_engine.ITEM_CHARS


def test_the_prompt_asks_for_five_to_seven_stories_with_an_opener_and_highlights():
    """s21's shape, with 223's count: "about 5", not "5 to 7".

    RYAN-DECISIONS 91: "5 stories is a good guide". `STORIES_MIN` is now the
    guide the sentence quotes and `STORIES_MAX` is the ceiling the padding
    clause still refuses to reach for; the range phrasing went with the
    coverage floor, because "5 to 7" reads as a quota to fill.
    """
    messages = briefing_engine.prompt([{"title": "A storm"}, {"title": "A strike"}], DAY)
    system = messages[0]["content"]
    assert messages[0]["role"] == "system" and messages[1]["role"] == "user"
    assert "about 5 stories" in system
    assert "5 to 7 stories" not in system
    assert briefing_engine.HIGHLIGHTS == "## Highlights" and "'## Highlights'" in system
    assert "opener" in system.lower() or "Open with" in system
    assert "A storm" in messages[1]["content"] and "2026-09-06" in messages[1]["content"]


def test_the_prompt_forbids_inventing_and_forbids_padding():
    system = briefing_engine.prompt([{"title": "A storm"}], DAY)[0]["content"]
    assert "Do not invent" in system
    assert "do not pad" in system


def test_the_summary_is_clipped(store):
    cache_row(store)
    briefing_engine.nightly(store, ctx(Gateway("y" * 9000)), DAY, now=NOW)
    row = read_state(store, briefing_engine.BRIEFING_STATE)
    assert len(row["today"]) == briefing_engine.SUMMARY_CHARS


def test_the_clustering_constants_are_recorded_as_not_carried():
    """s21's Jaccard 0.18, singleton 1.2 and PRUNE_DAYS 7 operate on a scored
    `all_items.json` the port does not produce. Recorded, with the reason, so
    "every rule has a test or a reason" is checkable from the code."""
    assert briefing_engine.NOT_CARRIED == (
        "JACCARD_MIN 0.18", "SINGLETON_SCORE_MIN 1.2", "PRUNE_DAYS 7"
    )


# ==========================================================================
# 6. Registration
# ==========================================================================


def test_the_faculty_registers_tier_a_priority_2_after_the_digest():
    from mind import faculties as faculties_mod

    faculties_mod.assemble()
    faculty = nightly_mod.get("briefing")
    assert faculty is not None
    assert (faculty.tier, faculty.priority) == ("a", 2)
    assert faculty.order == faculties_mod.ORDER["briefing"] == 94
    assert faculty.deps == ("daily_digest",)
    assert faculty.timeout_s == briefing_engine.FACULTY_TIMEOUT_S


def test_the_outcome_is_json_serialisable(store):
    import json

    cache_row(store)
    out = briefing_engine.nightly(store, ctx(Gateway(SUMMARY)), DAY, now=NOW)
    assert json.loads(json.dumps(out)) == out
