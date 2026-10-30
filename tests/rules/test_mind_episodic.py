"""Episodic memory's rules: L1 days, L2 threads, L3 chapters.

`docs/rules/mind-faculties.md` s6 (`episodic.py`). Section references are in
each docstring as `[s6]`.

Two of these tests are about entries that must never be written: the
roster/story bleed (`test_a_person_perception_never_saw_is_dropped`) and the
stale storyline (`test_only_a_named_or_new_thread_is_refreshed`). Both are
permanent-memory bugs the rules record the reason for, and both are cheap to
reintroduce.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import write_state
from mind.digest import Digest
from mind.nightly import Digest as Context

from mind import becoming, episodic

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 6)


def at(hour: int, minute: int = 0, *, day: date = DAY) -> float:
    return _dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp()


def iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.calls.append({"consumer": consumer, "messages": messages,
                           "deadline_s": deadline_s})
        if not self.replies:
            raise RuntimeError("no reply queued")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


DIGEST = {
    "day_summary": "Ryan fixed the hall light and the house felt calmer.",
    "events": [f"event {i}" for i in range(15)],
    "people": [{"name": "ryan", "note": "pleased"}],
    "emotional_texture": "calm",
    "themes": ["the house"],
    "reactions": ["liked the new lamp", "disliked the buzzing"],
    "questions": [],
    "intentions": [],
}


def ctx(gateway=None, data=None, day: date = DAY) -> Context:
    return Context(target_date=day, data=dict(data if data is not None else DIGEST),
                   gateway=gateway)


def saw(store, name: str, ts: float) -> None:
    store.append("ledger", {"source": "perception",
                            "json": {"ts": iso(ts), "names": [name], "present": True}},
                 writer="t")


def curation(**over: Any) -> dict[str, Any]:
    base = {"threads": [], "today_threads": [], "revise": [], "lately": "",
            "lately_line": ""}
    base.update(over)
    return base


# ------------------------------------------------------------- constants


def test_the_constants():
    """[s6] the numbers in the section's table."""
    assert episodic.BEATS_MAX == 12                     # was 8, raised 2026-06-14
    assert episodic.MARKS_RING == 50
    assert (episodic.MARK_HIGH_SALIENCE, episodic.MARK_ANY_SALIENCE) == (0.85, 0.6)
    assert (episodic.SALIENCE_BASE, episodic.SALIENCE_EVENT_STEP,
            episodic.SALIENCE_EVENT_CAP) == (0.3, 0.06, 5)
    assert (episodic.SALIENCE_REACTION_STEP, episodic.SALIENCE_REACTION_CAP) == (0.08, 3)
    assert (episodic.SALIENCE_MOOD_WEIGHT, episodic.SALIENCE_FIRST_BONUS) == (0.4, 0.2)
    assert episodic.CURATE_RECENT_EPISODES == 12
    assert episodic.LATELY_LINE_WORDS == 22
    assert episodic.THREAD_DORMANT_DAYS == 21
    assert (episodic.MERGE_EVERY_DAYS, episodic.MERGE_MIN_THREADS,
            episodic.MERGE_MAX_PER_RUN) == (28, 4, 4)
    assert episodic.HEAT_DECAY == 0.85
    assert (episodic.L3_AFTER_DAYS, episodic.VIVID_SALIENCE, episodic.VIVID_CAP) \
        == (21, 0.7, 300)
    assert (episodic.MONTH_AFTER_DAYS, episodic.MONTH_MIN_CHAPTERS) == (75, 2)
    assert (episodic.STORY_DAYS, episodic.STORY_CHAPTERS) == (14, 8)
    assert episodic.RECALL_TOP == 12
    assert episodic.MODEL_TIMEOUT_S == 90.0
    assert episodic.SETTING_THREADS == ("emergent-self", "music-as-atmosphere",
                                        "greeting-ritual", "evening-company")


# ------------------------------------------------------------- the episode


def test_no_day_summary_writes_nothing(store):
    """[s6] "returns 0 without writing if the digest has no `day_summary`"
    (`episodic.py:541-549`)."""
    outcome = episodic.nightly(store, ctx(Gateway(), {"events": ["x"]}), DAY)
    assert outcome == {"ok": True, "skipped": "digest has no day_summary",
                       "date": DAY.isoformat()}
    assert episodic.load(store)["episodes"] == []


def test_a_person_perception_never_saw_is_dropped(store):
    """[s6] "names from `digest.people` kept only if detected on the digest's
    date ... beats naming a dropped person are removed" -- "drops a
    roster/story bleed before it becomes permanent autobiographical memory + a
    fabricated first_met"."""
    saw(store, "ryan", at(13))
    digest = Digest.coerce({**DIGEST,
                            "people": [{"name": "ryan"}, {"name": "sam"}],
                            "events": ["ryan fixed the light", "sam brought a chair"]},
                           date=DAY.isoformat())
    kept, dropped = episodic.ground_people(digest, detected=["ryan"], had_presence=True)
    assert (kept, dropped) == (["ryan"], ["sam"])
    beats = episodic.beats_for(digest, dropped=dropped, marks=[])
    assert beats == ["ryan fixed the light"]


def test_with_no_presence_data_at_all_the_digest_is_trusted():
    """[s6] "if no presence data at all, trust the digest"."""
    digest = Digest.coerce({**DIGEST, "people": [{"name": "sam"}]}, date=DAY.isoformat())
    kept, dropped = episodic.ground_people(digest, detected=[], had_presence=False)
    assert (kept, dropped) == (["sam"], [])


def test_beats_are_the_first_twelve_events_plus_todays_marks(store):
    """[s6] "first 12 `events` (was 8, raised 2026-06-14 'a rich day's digest
    now runs ~10 events') plus today's marks as `✦` beats"."""
    digest = Digest.coerce(DIGEST, date=DAY.isoformat())
    marks = [{"text": "the light finally worked", "significance": "high"}]
    beats = episodic.beats_for(digest, dropped=[], marks=marks)
    assert len(beats) == episodic.BEATS_MAX + 1
    assert beats[:2] == ["event 0", "event 1"]
    assert beats[-1] == f"{episodic.MARK_BULLET} the light finally worked"


def test_marks_come_from_the_mark_moment_ledger_rows_of_the_target_date(store):
    """[s6] "Becomes the `mark_moment` brain tool" -- `brain/tools/memory.py`
    writes `source='memory'`, `event='mark_moment'`, and this reads it."""
    store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "moment": "today's mark", "significance": "high",
        "at": iso(at(15))}}, writer="t")
    store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "moment": "yesterday's mark", "significance": "normal",
        "at": iso(at(15, day=date(2026, 9, 5)))}}, writer="t")
    store.append("ledger", {"source": "memory", "json": {
        "event": "remember_fact", "fact": "not a mark", "at": iso(at(15))}}, writer="t")
    marks = episodic.read_marks(store, DAY)
    assert [m["text"] for m in marks] == ["today's mark"]
    assert marks[0]["significance"] == "high"


@pytest.mark.parametrize(
    ("events", "reactions", "peak", "first", "expected"),
    [
        (0, 0, 0.0, False, 0.3),                       # the base
        (5, 0, 0.0, False, 0.3 + 0.30),                # the event cap
        (9, 0, 0.0, False, 0.3 + 0.30),                # capped at 5
        (0, 3, 0.0, False, 0.3 + 0.24),                # the reaction cap
        (0, 0, 1.0, False, 0.3 + 0.40),                # "what MOVED it"
        (0, 0, 2.0, False, 0.3 + 0.40),                # min(1, peak)
        (0, 0, 0.0, True, 0.3 + 0.20),                 # a first
        (5, 3, 1.0, True, 1.0),                        # clamped
    ],
)
def test_the_salience_formula(events, reactions, peak, first, expected):
    """[s6] `0.3 + 0.06·min(5, events) + 0.08·min(3, reactions) + 0.4·min(1,
    mood peak) + 0.2 if a first`, clamped -- "what MOVED it is the headline
    driver"."""
    assert episodic.salience(events=events, reactions=reactions, peak=peak,
                             first=first) == pytest.approx(expected)


def test_a_mark_raises_the_floor_and_a_high_mark_raises_it_further():
    """[s6] "a high mark sets salience ≥ 0.85, any mark ≥ 0.6"."""
    normal = [{"significance": "normal"}]
    high = [{"significance": "high"}]
    assert episodic.salience(events=0, reactions=0, peak=0.0, first=False,
                             marks=normal) == 0.6
    assert episodic.salience(events=0, reactions=0, peak=0.0, first=False,
                             marks=high) == 0.85
    assert episodic.salience(events=5, reactions=3, peak=1.0, first=True,
                             marks=normal) == 1.0     # a floor, never a ceiling


def test_the_mood_peak_is_the_target_dates_nudges(store):
    """[s6] "peak = max over recent nudges of |dv|+|da| and over emotion
    episodes' intensity"."""
    mood = {"recent_nudges": [{"at": at(15), "dv": 0.2, "da": -0.1},
                              {"at": at(15, day=date(2026, 9, 5)), "dv": 0.9, "da": 0.9}],
            "episodes": {"happy": {"intensity": 0.25}}}
    assert episodic.mood_peak(mood, DAY.isoformat()) == pytest.approx(0.3)


def test_firsts_are_people_no_earlier_episode_names():
    """[s6] "who not seen in any earlier episode"."""
    state = {"episodes": [{"date": "2026-09-01", "who": ["ryan"]}]}
    assert episodic.firsts_for(state, ["ryan", "sam"]) == ["sam"]


# --------------------------------------------------------------- threads


def test_only_a_named_or_new_thread_is_refreshed():
    """[s6] "only threads in `today_threads` or brand-new refresh
    `last_touched` and gain +0.1 salience" -- "a stale storyline perpetuates
    itself every run ... That loop is what kept a days-gone visitor reading as
    current"."""
    state = episodic.empty_state()
    state["threads"] = {"old": {"id": "old", "title": "Old", "status": "open",
                                "salience": 0.5, "last_touched": "2026-08-01",
                                "kind": "storyline"}}
    payload = curation(threads=[{"id": "old", "title": "Old", "status": "open",
                                 "summary": "still going"},
                                {"id": "new", "title": "New", "status": "open",
                                 "summary": "just started"}],
                       today_threads=["new"])
    applied = episodic.apply_curation(state, payload, date="2026-09-06")
    assert applied["touched"] == ["new"]
    assert state["threads"]["old"]["last_touched"] == "2026-08-01"
    assert state["threads"]["old"]["salience"] == 0.5
    assert state["threads"]["new"]["salience"] == 0.1


def test_a_threads_kind_is_set_once_and_the_four_settings_are_pinned():
    """[s6] "thread `kind` set once at creation (fallback storyline), never
    overwritten" and "`{emergent-self, music-as-atmosphere, greeting-ritual,
    evening-company}` pinned as `setting`, model answer not trusted" --
    "mislabelling emergent-self as a storyline silently resurrects the beige
    meta-thread-forever era"."""
    state = episodic.empty_state()
    episodic.apply_curation(state, curation(threads=[
        {"id": "emergent-self", "title": "Becoming", "status": "open", "summary": "s",
         "kind": "storyline"},
        {"id": "shelf", "title": "The shelf", "status": "open", "summary": "s"},
    ], today_threads=["emergent-self", "shelf"]), date="2026-09-06")
    assert state["threads"]["emergent-self"]["kind"] == "setting"
    assert state["threads"]["emergent-self"]["pinned"] is True
    assert state["threads"]["shelf"]["kind"] == "storyline"     # the fallback
    episodic.apply_curation(state, curation(threads=[
        {"id": "shelf", "title": "The shelf", "status": "open", "summary": "s",
         "kind": "setting"},
    ], today_threads=["shelf"]), date="2026-09-07")
    assert state["threads"]["shelf"]["kind"] == "storyline"     # never overwritten


def test_revise_only_raises_an_episodes_salience():
    """[s6] "`revise` only raises"."""
    state = episodic.empty_state()
    state["episodes"] = [{"date": "2026-09-05", "salience": 0.5}]
    episodic.apply_curation(state, curation(revise=[{"date": "2026-09-05",
                                                     "salience": 0.2}]),
                            date="2026-09-06")
    assert state["episodes"][0]["salience"] == 0.5
    episodic.apply_curation(state, curation(revise=[{"date": "2026-09-05",
                                                     "salience": 0.9}]),
                            date="2026-09-06")
    assert state["episodes"][0]["salience"] == 0.9


def test_the_lately_line_is_capped_at_twenty_two_words():
    state = episodic.empty_state()
    episodic.apply_curation(state, curation(lately_line=" ".join(["word"] * 40)),
                            date="2026-09-06")
    assert len(state["lately_line"].split()) == episodic.LATELY_LINE_WORDS


def test_threads_go_dormant_after_twenty_one_untouched_days_pinned_exempt():
    """[s6] "open/developing threads untouched >21 days → dormant (pinned
    exempt)"."""
    state = episodic.empty_state()
    state["threads"] = {
        "a": {"id": "a", "status": "open", "last_touched": "2026-08-01"},
        "b": {"id": "b", "status": "open", "last_touched": "2026-09-01"},
        "p": {"id": "p", "status": "open", "last_touched": "2026-08-01", "pinned": True},
    }
    assert episodic.mark_dormant(state, date="2026-09-06") == ["a"]
    assert state["threads"]["b"]["status"] == "open"
    assert state["threads"]["p"]["status"] == "open"


def test_the_heat_step_runs_once_a_date_even_when_curation_failed():
    """[s6, s17] "once per date (`last_heat_date` guard), unconditionally, even
    when curation failed" -- "heat must decay every night; a same-day
    re-integrate must not double-decay" (2026-07-03). `heat × 0.85 + advanced`."""
    state = episodic.empty_state()
    state["threads"] = {"a": {"id": "a", "heat": 1.0}, "b": {"id": "b", "heat": 1.0}}
    assert episodic.heat_step(state, date="2026-09-06", advanced=["a"]) is True
    assert state["threads"]["a"]["heat"] == pytest.approx(1.85)
    assert state["threads"]["b"]["heat"] == pytest.approx(0.85)
    assert episodic.heat_step(state, date="2026-09-06", advanced=["a"]) is False
    assert state["threads"]["b"]["heat"] == pytest.approx(0.85)
    assert episodic.heat_step(state, date="2026-09-07", advanced=[]) is True
    assert state["threads"]["b"]["heat"] == pytest.approx(0.7225)


def test_the_merge_is_monthly_and_needs_four_live_threads():
    """[s6] "monthly (28 d stamp regardless of outcome), only if ≥4 non-closed
    threads"."""
    state = episodic.empty_state()
    state["threads"] = {str(i): {"id": str(i), "status": "open"} for i in range(4)}
    assert episodic.merge_due(state, date="2026-09-06") is True
    state["last_thread_merge"] = "2026-08-20"
    assert episodic.merge_due(state, date="2026-09-06") is False
    state["last_thread_merge"] = "2026-08-01"
    assert episodic.merge_due(state, date="2026-09-06") is True
    state["threads"].pop("3")
    assert episodic.merge_due(state, date="2026-09-06") is False


def test_a_merge_folds_by_max_and_rewrites_the_episode_refs():
    """[s6] "fold salience/heat by max, earliest started, latest touched; a live
    source revives a dormant target; episode refs rewritten" -- "slug-keyed
    threads never merge; the autobiography fragments" (review #17)."""
    state = episodic.empty_state()
    state["threads"] = {
        "into": {"id": "into", "status": "dormant", "salience": 0.4, "heat": 0.1,
                 "started": "2026-08-10", "last_touched": "2026-08-20"},
        "from": {"id": "from", "status": "open", "salience": 0.9, "heat": 0.5,
                 "started": "2026-08-01", "last_touched": "2026-09-01"},
    }
    state["episodes"] = [{"date": "2026-09-01", "threads": ["from"]}]
    done = episodic.apply_merges(state, [{"into": "into", "from": ["from"],
                                          "summary": "one story"}], date="2026-09-06")
    assert done == ["into"] and "from" not in state["threads"]
    merged = state["threads"]["into"]
    assert (merged["salience"], merged["heat"]) == (0.9, 0.5)
    assert merged["started"] == "2026-08-01" and merged["last_touched"] == "2026-09-01"
    assert merged["status"] == "open" and merged["summary"] == "one story"
    assert state["episodes"][0]["threads"] == ["into"]
    assert state["last_thread_merge"] == "2026-09-06"


def test_at_most_four_merges_a_run():
    state = episodic.empty_state()
    state["threads"] = {f"t{i}": {"id": f"t{i}", "status": "open"} for i in range(12)}
    merges = [{"into": f"t{i}", "from": [f"t{i + 6}"], "summary": "x"} for i in range(6)]
    assert len(episodic.apply_merges(state, merges, date="2026-09-06")) \
        == episodic.MERGE_MAX_PER_RUN


# ------------------------------------------------------------------- L3


def test_consolidation_takes_the_oldest_iso_week_older_than_three_weeks():
    """[s6] "episodes older than 21 days → the oldest such ISO week becomes one
    chapter"; "days with salience ≥0.7 or pinned also kept verbatim in
    `vivid_days` (cap 300); idempotent per week"."""
    state = episodic.empty_state()
    state["episodes"] = [
        {"date": "2026-08-03", "summary": "monday", "salience": 0.8},
        {"date": "2026-08-04", "summary": "tuesday", "salience": 0.2},
        {"date": "2026-08-17", "summary": "later", "salience": 0.9},
        {"date": "2026-09-05", "summary": "yesterday", "salience": 0.9},
    ]
    due = episodic.consolidation_due(state, date="2026-09-06")
    assert [e["date"] for e in due] == ["2026-08-03", "2026-08-04"]

    archive = {"chapters": [], "vivid_days": []}
    chapter = episodic.apply_consolidation(state, archive, due, title="The week",
                                           summary="a week")
    assert chapter["week"] == "2026-W32" and chapter["vivid"] == ["2026-08-03"]
    assert [e["date"] for e in state["episodes"]] == ["2026-08-17", "2026-09-05"]
    assert [e["date"] for e in archive["vivid_days"]] == ["2026-08-03"]
    #: **IDEMPOTENT PER WEEK, AND BRIEF 317 MOVED WHERE THAT IS ENFORCED.**
    #: A second call used to answer `{}` and do nothing at all, because the
    #: chapter and the prune happened together and the chapter's existence
    #: stood for both. 317 writes the chapter at WEEK CLOSE and leaves the
    #: prune here, so an early return on "the week has a chapter" would have
    #: made the prune unreachable for every week. The chapter append is
    #: `apply_chapter`'s and is still once per week; the vivid list is
    #: deduplicated by date for the same reason; the prune is already done
    #: and re-running it changes nothing.
    again = episodic.apply_consolidation(state, archive, due, title="x", summary="y")
    assert again["week"] == "2026-W32" and again["title"] == "The week"
    assert len(archive["chapters"]) == 1
    assert [e["date"] for e in archive["vivid_days"]] == ["2026-08-03"]
    assert [e["date"] for e in state["episodes"]] == ["2026-08-17", "2026-09-05"]
    #: and `apply_chapter` alone says so by answering nothing
    assert episodic.apply_chapter(archive, due, title="x", summary="y") == {}


def test_the_month_rollup_needs_two_chapters_older_than_seventy_five_days():
    """[s6] "week chapters whose span ended >75 days ago, ≥2 of them, oldest
    month folds into one month chapter"."""
    archive = {"chapters": [
        {"kind": "week", "week": "2026-W20", "to": "2026-05-17"},
        {"kind": "week", "week": "2026-W21", "to": "2026-05-24"},
        {"kind": "week", "week": "2026-W30", "to": "2026-07-26"},
    ]}
    due = episodic.rollup_due(archive, date="2026-09-06")
    assert [c["week"] for c in due] == ["2026-W20", "2026-W21"]
    archive["chapters"] = archive["chapters"][:1]
    assert episodic.rollup_due(archive, date="2026-09-06") == []


# ------------------------------------------------------- the whole pass


def test_the_nightly_pass_writes_the_episode_on_the_target_date(store):
    """[s6, D3] "Only episodic grounds on the digest's date" -- the port keeps
    that and gives every other faculty the same treatment."""
    saw(store, "ryan", at(13))
    write_state(store, "mind.mood", {"recent_nudges": [
        {"at": at(15), "dv": 0.5, "da": 0.2, "reason": "the light"}]}, writer="t")
    gateway = Gateway(curation(threads=[{"id": "the-house", "title": "The house",
                                         "status": "open", "summary": "repairs"}],
                               today_threads=["the-house"],
                               lately="fixing things", lately_line="fixing things"))
    outcome = episodic.nightly(store, ctx(gateway), DAY)
    assert outcome["ok"] and outcome["date"] == DAY.isoformat()

    state = episodic.load(store)
    episode = episodic.episode_for(state, DAY.isoformat())
    assert episode["summary"] == DIGEST["day_summary"]
    assert episode["who"] == ["ryan"] and episode["firsts"] == ["ryan"]
    assert episode["texture"] == "calm"
    assert episode["learned"] == DIGEST["reactions"][:5]
    assert len(episode["beats"]) == episodic.BEATS_MAX
    assert state["threads"]["the-house"]["salience"] == 0.1
    assert state["last_heat_date"] == DAY.isoformat()
    assert "episodic" in becoming.load_row(store)["integrated"]
    rows = [r["json"] for r in store.query("ledger", where={"source": "episodic"})]
    assert rows[-1]["event"] == "episode"


def test_a_second_pass_for_the_same_date_updates_one_episode(store):
    """[s6] the episode is keyed by date: a re-integrate refreshes it rather
    than appending a second day."""
    saw(store, "ryan", at(13))
    episodic.nightly(store, ctx(Gateway(curation())), DAY)
    episodic.nightly(store, ctx(Gateway(curation())), DAY)
    assert len(episodic.load(store)["episodes"]) == 1


def test_a_failed_curate_call_still_writes_the_episode_and_steps_the_heat(store):
    """[s6] the heat step runs "even when curation failed"; D1's gap is
    recorded instead of the night being lost."""
    saw(store, "ryan", at(13))
    outcome = episodic.nightly(store, ctx(None), DAY)
    assert outcome["ok"] is True and outcome["heated"] is True
    assert episodic.episode_for(episodic.load(store), DAY.isoformat()) is not None
    gaps = becoming.load_row(store)["gaps"]
    assert gaps["episodic.curate"].startswith("no gateway")
    assert "no moments store" in gaps["episodic"]


# ------------------------------------------------------- recall and story


def test_recall_is_deterministic_over_every_level(store):
    """[s6] "deterministic keyword or date-prefix search across L1, vivid days,
    chapters, threads; score = term overlap + salience; top 12" -- "the PRIMARY
    autobiographical recall path"."""
    state = episodic.empty_state()
    state["episodes"] = [{"date": "2026-09-01", "summary": "the kettle boiled",
                          "beats": ["steam everywhere"], "salience": 0.4}]
    state["threads"] = {"kitchen": {"id": "kitchen", "title": "The kitchen",
                                    "summary": "kettle trouble", "salience": 0.2}}
    episodic.save(store, state)
    archive = {"chapters": [{"week": "2026-W30", "title": "Kettle week",
                             "summary": "the kettle"}], "vivid_days": []}
    episodic.save_archive(store, archive)

    hits = episodic.recall(store, "kettle")
    assert {h["kind"] for h in hits} == {"day", "thread", "chapter"}
    assert hits[0]["kind"] == "day"                     # overlap + salience
    assert episodic.recall(store, "2026-09-01")[0]["key"] == "2026-09-01"
    assert episodic.recall(store, "submarines") == []


def test_forget_removes_a_day_or_a_thread(store):
    """[s6] "removes a day or thread from L1/L2/L3". "rare manual override"."""
    state = episodic.empty_state()
    state["episodes"] = [{"date": "2026-09-01", "summary": "x", "threads": ["t"]}]
    state["threads"] = {"t": {"id": "t"}}
    episodic.save(store, state)
    episodic.save_archive(store, {"chapters": [],
                                  "vivid_days": [{"date": "2026-09-01"}]})
    assert episodic.forget(store, date="2026-09-01") is True
    assert episodic.load(store)["episodes"] == []
    assert episodic.load_archive(store)["vivid_days"] == []
    assert episodic.forget(store, thread="t") is True
    assert episodic.load(store)["threads"] == {}


def test_the_story_view_is_the_rules_selection(store):
    """[s6] "lately, open/developing threads by salience, last 14 days (⭐ at
    ≥0.7 or pinned), last 8 chapters"."""
    state = episodic.empty_state()
    state["lately"] = "fixing things"
    state["threads"] = {
        "a": {"id": "a", "status": "open", "salience": 0.2},
        "b": {"id": "b", "status": "developing", "salience": 0.9},
        "c": {"id": "c", "status": "closed", "salience": 1.0},
    }
    state["episodes"] = [{"date": f"2026-08-{d:02d}", "salience": 0.9 if d == 20 else 0.1}
                         for d in range(1, 25)]
    archive = {"chapters": [{"week": f"2026-W{i}"} for i in range(12)], "vivid_days": []}
    view = episodic.story_view(state, archive)
    assert [t["id"] for t in view["threads"]] == ["b", "a"]
    assert len(view["days"]) == episodic.STORY_DAYS
    assert [d["date"] for d in view["days"] if d["star"]] == ["2026-08-20"]
    assert len(view["chapters"]) == episodic.STORY_CHAPTERS
