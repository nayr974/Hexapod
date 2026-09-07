"""People's rules: four tiers, one gate, and the familiarity D3 was eating.

`docs/rules/mind-faculties.md` s7 (`people.py`). Section references are in each
docstring as `[s7]`.

`test_familiarity_grows_on_the_day_they_were_actually_seen` is **extraction bug
1** at the place the extraction found it: "at 03:15 every visitor from the
digested day is 'not seen today' and their familiarity decays instead of
growing" (D3).
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.nightly import Digest as Context

from mind import becoming, people
from mind import taste as taste_engine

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
    "day_summary": "Ryan spent the afternoon at the desk.",
    "events": ["Ryan fixed the hall light"],
    "people": [{"name": "ryan", "note": "said he prefers the warm bulb"}],
    "emotional_texture": "calm",
    "themes": [], "reactions": [], "questions": [], "intentions": [],
}


def ctx(gateway=None, data=None, day: date = DAY) -> Context:
    return Context(target_date=day, data=dict(data if data is not None else DIGEST),
                   gateway=gateway)


def enrol(store, name: str, *, seen: float | None = None) -> None:
    """A `person` entity, which is the port's `identity_last_seen` key."""
    store.set("entities", f"person:{name}",
              {"kind": "person", "label": name,
               "last_seen": iso(seen if seen is not None else at(13))}, writer="t")


def snapshot(store, names: list[str], ts: float) -> None:
    store.append("ledger", {"source": "perception",
                            "json": {"ts": iso(ts), "names": names,
                                     "present": bool(names)}}, writer="t")


# ------------------------------------------------------------- constants


def test_the_constants():
    """[s7] the numbers in the section's table."""
    assert (people.PRIMARY, people.PRIMARY_FAMILIARITY) == ("ryan", 0.3)
    assert people.DORMANT_ABSENT_DAYS == 30
    assert (people.REGULAR_FAMILIARITY, people.OCCASIONAL_FAMILIARITY) == (0.5, 0.2)
    assert (people.FAMILIARITY_SEEN_STEP, people.FAMILIARITY_NOTE_STEP) == (0.04, 0.02)
    assert people.FAMILIARITY_HL_D == 60
    assert (people.WARMTH_BASELINE, people.WARMTH_NOTE_CLAMP,
            people.WARMTH_HALFLIFE_D) == (0.1, 0.2, 45)
    assert (people.WARMTH_OPINION_KEEP, people.WARMTH_OPINION_BLEND) == (0.8, 0.2)
    assert people.PROVENANCE_SALIENCE == {"stated": 0.9, "observed": 0.6,
                                          "speculated": 0.3}
    assert people.FACT_HALFLIFE_D == {"life": 3650, "trait": 365, "pref": 180,
                                      "relation": 180, "state": 21, "event": 90}
    assert people.FACT_ARCHIVE_FLOOR == 0.15
    assert (people.FACTS_CAP, people.ARCHIVE_CAP, people.ARCHIVE_SLICE) == (50, 2000, 12)
    assert (people.MODEL_TIMEOUT_S, people.SEEN_RECENT_DAYS) == (60.0, 2)
    assert (people.SUMMARY_WORDS, people.SUMMARY_CHARS) == (24, 200)
    assert (people.NOTES_RING, people.NOTES_KEEP) == (20, 3)
    assert people.CADENCE_WINDOW_DAYS == 90
    assert (people.SEAM_SEEN_DAYS, people.SEAM_MIN_FACTS,
            people.SEAM_CURIOSITY_SALIENCE, people.SEAM_WARMTH_FLOOR) == (3, 3, 0.5, 0.4)


def test_ryan_starts_primary_and_everyone_else_starts_new():
    """[s7] "`ryan` starts `primary`, familiarity 0.3" (`people.py:60,140-141`)."""
    ryan = people.new_record("ryan", date=DAY.isoformat())
    assert (ryan["status"], ryan["familiarity"]) == ("primary", 0.3)
    sam = people.new_record("Sam", date=DAY.isoformat())
    assert (sam["status"], sam["familiarity"], sam["display"]) == ("new", 0.0, "Sam")
    assert sam["warmth"] == people.WARMTH_BASELINE


@pytest.mark.parametrize(
    ("familiarity", "last_seen", "expected"),
    [
        (0.9, "2026-09-06", "regular"),
        (0.5, "2026-09-06", "regular"),
        (0.49, "2026-09-06", "occasional"),
        (0.2, "2026-09-06", "occasional"),
        (0.19, "2026-09-06", "new"),
        (0.9, "2026-07-01", "dormant"),          # absent > 30 d beats familiarity
    ],
)
def test_the_status_ladder(familiarity, last_seen, expected):
    """[s7] "primary; dormant if absent >30 d; regular if familiarity ≥0.5;
    occasional ≥0.2; else new", in that order."""
    record = people.new_record("sam", date="2026-01-01")
    record.update(familiarity=familiarity, last_seen=last_seen)
    assert people.status_for(record, date=DAY.isoformat()) == expected


def test_primary_is_primary_whatever_the_numbers():
    record = people.new_record("ryan", date="2026-01-01")
    record["last_seen"] = "2026-01-01"
    assert people.status_for(record, date=DAY.isoformat()) == "primary"


# ---------------------------------------------------------- familiarity


def test_familiarity_grows_on_the_day_they_were_actually_seen():
    """[D3] **extraction bug 1, fixed.**

    "+0.04·(1−f) on a day seen; else decay to 0 at 60-day half-life" (s7). The
    bug was in the *day*: `people.py run --from-digest` computed `seen_today`
    against `iso(now)`, so at 03:15 a visitor from the digested day was "not
    seen today" and this decayed instead of stepping.
    """
    record = people.new_record("sam", date="2026-09-05")
    record["familiarity"] = 0.5
    assert people.familiarity_step(record, date=DAY.isoformat(), seen=True) \
        == pytest.approx(0.52)
    assert record["familiarity_at"] == DAY.isoformat()


def test_familiarity_decays_at_a_sixty_day_half_life_and_composes_exactly():
    """[s7] the decay, and the stamp that makes two runs for one date compose
    once (curiosity's "repeated commits compose EXACTLY" applied here)."""
    record = people.new_record("sam", date="2026-07-08")
    record["familiarity"] = 0.8
    record["familiarity_at"] = "2026-07-08"
    assert people.familiarity_step(record, date="2026-09-06", seen=False) \
        == pytest.approx(0.4, abs=0.01)          # 60 days
    assert people.familiarity_step(record, date="2026-09-06", seen=False) \
        == pytest.approx(0.4, abs=0.01)          # same date: no second decay


def test_a_note_bumps_familiarity_by_the_smaller_step():
    """[s7] "+0.02·(1−f) per note/fact"."""
    record = people.new_record("sam", date=DAY.isoformat())
    record["familiarity"] = 0.5
    assert people.note_bump(record) == pytest.approx(0.51)


# --------------------------------------------------------------- warmth


def test_warmth_decays_toward_its_baseline_and_clamps_the_note_delta():
    """[s7] "baseline 0.1; per-note delta clamped ±0.2; decays toward baseline
    at 45-day half-life"."""
    record = people.new_record("sam", date="2026-07-23")
    record.update(warmth=0.5, warmth_at="2026-07-23")
    assert people.warmth_step(record, date="2026-09-06") == pytest.approx(0.3, abs=0.01)
    record["warmth_at"] = "2026-09-06"
    assert people.warmth_step(record, date="2026-09-06", delta=0.9) \
        == pytest.approx(0.5, abs=0.01)          # +0.2, the clamp


def test_the_opinion_blend_is_the_loop_guarded_eighty_twenty():
    """[s7] "warmth = 0.8·warmth + 0.2·mean(active A3 opinion stances with
    subject == person, source ≠ c1)" -- "never fold a C1-seeded opinion back
    into warmth (loop guard)"."""
    record = people.new_record("sam", date=DAY.isoformat())
    record.update(warmth=0.5, warmth_at=DAY.isoformat())
    assert people.warmth_step(record, date=DAY.isoformat(), opinions=[1.0, 0.0]) \
        == pytest.approx(0.5)                    # 0.8*0.5 + 0.2*0.5
    record.update(warmth=0.5, warmth_at=DAY.isoformat())
    assert people.warmth_step(record, date=DAY.isoformat(), opinions=[]) == 0.5


# ---------------------------------------------------------------- facts


def test_a_facts_salience_starts_at_its_provenance_and_decays_by_kind():
    """[s7] "Provenance salience: stated 0.9, observed 0.6, speculated 0.3" and
    the kind half-lives."""
    record = people.new_record("sam", date="2026-09-06")
    fact = people.add_fact(record, "keeps a blue mug", kind="pref",
                           provenance="observed", date="2026-09-06")
    assert fact["salience"] == 0.6
    assert people.fact_salience(fact, date="2026-09-06") == 0.6
    assert people.fact_salience(fact, date="2027-03-05") == pytest.approx(0.3, abs=0.01)


def test_facts_dedupe_by_text():
    """[s7] "adds deduped by text"."""
    record = people.new_record("sam", date="2026-09-06")
    assert people.add_fact(record, "likes tea", kind="pref", provenance="stated",
                           date="2026-09-06") is not None
    assert people.add_fact(record, "Likes  tea!", kind="pref", provenance="stated",
                           date="2026-09-07") is None
    assert len(record["facts"]) == 1
    assert record["facts"][0]["last_confirmed"] == "2026-09-07"


def test_expiry_beats_the_stated_exemption():
    """[s7] "`valid_until` past → archived as `expired` (beats exemption)"."""
    record = people.new_record("sam", date="2026-09-06")
    people.add_fact(record, "is away until Friday", kind="state", provenance="stated",
                    date="2026-08-01", valid_until="2026-09-01")
    archived = people.decay_facts(record, date="2026-09-06")
    assert [a["archived_as"] for a in archived] == ["expired"]
    assert record["facts"] == []


def test_a_stated_or_pinned_fact_never_decays_out():
    """[s7] "stated or pinned exempt"."""
    record = people.new_record("sam", date="2026-09-06")
    people.add_fact(record, "grew up in Halifax", kind="event", provenance="stated",
                    date="2020-01-01")
    people.add_fact(record, "pinned thing", kind="state", provenance="observed",
                    date="2020-01-01", pinned=True)
    assert people.decay_facts(record, date="2026-09-06") == []
    assert len(record["facts"]) == 2


def test_a_faded_fact_is_archived_unless_a_taste_word_overlaps():
    """[s7] "below 0.15 → archived as `decayed` unless a word overlaps a taste
    target's key/label/keywords" -- "shared-interest facts resist culling (M5)"."""
    record = people.new_record("sam", date="2026-09-06")
    people.add_fact(record, "was restless today", kind="state", provenance="observed",
                    date="2026-06-01")
    people.add_fact(record, "plays the trombone", kind="state", provenance="observed",
                    date="2026-06-01")
    archived = people.decay_facts(record, date="2026-09-06", taste_words=["trombone"])
    assert [a["text"] for a in archived] == ["was restless today"]
    assert [f["text"] for f in record["facts"]] == ["plays the trombone"]


def test_the_fifty_fact_cap_archives_the_weakest_droppable_one():
    """[s7] "50 per person; weakest non-stated, non-pinned archived as
    `capped`"."""
    record = people.new_record("sam", date="2026-09-06")
    for i in range(people.FACTS_CAP):
        people.add_fact(record, f"stated fact {i}", kind="life", provenance="stated",
                        date="2026-09-06")
    people.add_fact(record, "a weak observation", kind="life", provenance="observed",
                    date="2026-09-06")
    archived = people.decay_facts(record, date="2026-09-06")
    assert [a["archived_as"] for a in archived] == ["capped"]
    assert archived[0]["text"] == "a weak observation"
    assert len(record["facts"]) == people.FACTS_CAP


def test_the_archive_caps_and_the_curator_sees_a_relevance_slice():
    """[s7] "per-person cap 2000; curator sees a keyword-relevance slice of 12"."""
    archive: dict = {"archive": {}}
    people.archive_facts(archive, "sam", [{"text": f"fact {i}"}
                                          for i in range(people.ARCHIVE_CAP + 5)])
    assert len(archive["archive"]["sam"]) == people.ARCHIVE_CAP
    people.archive_facts(archive, "sam", [{"text": "plays the trombone loudly"}])
    chosen = people.archive_slice(archive, "sam", ["trombone"])
    assert len(chosen) == people.ARCHIVE_SLICE
    assert chosen[0]["text"] == "plays the trombone loudly"


def test_remember_facts_state_rows_are_adopted_into_the_tier(store):
    """`brain/tools/memory.py` writes `fact.<who>.<kind>.<slug>` -- "the grammar
    6.4 will read". This is 6.4 reading it."""
    store.set("state", "fact.sam.pref.likes-his-coffee-black",
              {"json": {"who": "sam", "fact": "likes his coffee black", "kind": "pref",
                        "provenance": "stated", "pin": False, "valid_until": None}},
              writer="brain.tools.memory")
    record = people.new_record("sam", date=DAY.isoformat())
    assert people.adopt_tool_facts(store, record, date=DAY.isoformat()) == 1
    assert record["facts"][0]["text"] == "likes his coffee black"
    assert record["facts"][0]["provenance"] == "stated"
    assert people.adopt_tool_facts(store, record, date=DAY.isoformat()) == 0   # deduped


# ------------------------------------------------------------- presence


def test_an_arrival_is_a_name_in_snapshot_n_but_not_n_minus_one(store):
    """[s3] `person_arrival_events` (`reachy_common.py:439-442`): "the ONE
    per-person presence model"."""
    snapshot(store, [], at(8))
    snapshot(store, ["ryan"], at(9))
    snapshot(store, ["ryan"], at(10))            # still here: not a second arrival
    snapshot(store, [], at(11))
    snapshot(store, ["ryan", "sam"], at(12))
    events = people.arrival_events(store, now=at(13))
    assert [round(t) for t in events["ryan"]] == [round(at(9)), round(at(12))]
    assert [round(t) for t in events["sam"]] == [round(at(12))]


def test_cadence_is_the_median_inter_visit_gap_and_none_below_two_visits():
    """[s3] `cadence_days` (`reachy_common.py:459-465`)."""
    assert people.cadence_days([]) is None
    assert people.cadence_days([at(9)]) is None
    visits = [at(9, day=date(2026, 9, d)) for d in (1, 3, 4, 10)]
    assert people.cadence_days(visits) == 2.0    # gaps of 2, 1, 6
    assert people.cadence_days([at(9, day=date(2026, 9, d)) for d in (1, 3, 9)]) == 4.0


def test_seen_on_reads_the_target_date_from_both_signals(store):
    """[s7] "identity_last_seen is the reliable signal (the cron presence-log
    alone is sparse)": the union, on the target date."""
    enrol(store, "ryan", seen=at(13))
    snapshot(store, ["sam"], at(14))
    snapshot(store, ["kim"], at(14, day=date(2026, 9, 5)))
    assert people.seen_on(store, DAY) == {"ryan", "sam"}


# ----------------------------------------------------------- enrollment


def test_only_an_enrolled_identity_gets_a_record(store):
    """[s7] "records only for keys of `identity_last_seen.json`, and not
    tombstoned in `forgotten`" -- "privacy: relationships, not dossiers"."""
    enrol(store, "ryan")
    outcome = people.nightly(store, ctx(Gateway({"add": [], "drop": [], "summary": ""}),
                                        {**DIGEST, "people": [{"name": "ryan"},
                                                              {"name": "stranger"}]}), DAY)
    assert outcome["ok"] is True
    assert set(people.load(store)["people"]) == {"ryan"}


def test_a_tombstone_keeps_a_person_out_until_an_explicit_act(store):
    """[s7] "explicit `enroll`, `note`, `fact` lift the tombstone"."""
    enrol(store, "sam")
    people.forget(store, "sam")
    assert people.load(store)["forgotten"] == ["sam"]
    people.nightly(store, ctx(Gateway(), {"day_summary": "", "events": [], "people": []}),
                   DAY)
    assert "sam" not in people.load(store)["people"]
    people.note(store, "sam", "said hello", date=DAY.isoformat())
    assert people.load(store)["forgotten"] == []
    assert "sam" in people.load(store)["people"]


# ---------------------------------------------------------- the curator


def test_the_model_pass_is_gated_on_notes_recency_or_a_missing_summary():
    """[s7] "only if they have notes, were seen in the last 2 days, or have no
    summary"."""
    record = people.new_record("sam", date="2026-09-06")
    record["summary"] = "a neighbour"
    record["last_seen"] = "2026-09-05"
    assert people.wants_model(record, date=DAY.isoformat()) is True     # 1 day
    record["last_seen"] = "2026-09-01"
    assert people.wants_model(record, date=DAY.isoformat()) is False
    record["summary"] = ""
    assert people.wants_model(record, date=DAY.isoformat()) is True
    record["summary"] = "a neighbour"
    record["notes"] = [{"text": "waved"}]
    assert people.wants_model(record, date=DAY.isoformat()) is True


def test_the_day_context_is_the_shared_day_plus_their_own_note():
    """[s7] "the day context is `Day:`+`Events:` from becoming.json plus that
    person's digest note" -- "the SHARED day is general context, NOT necessarily
    about this person"."""
    from mind.digest import Digest

    record = people.new_record("ryan", date=DAY.isoformat())
    messages = people.curate_messages(record, digest=Digest.coerce(DIGEST,
                                                                   date=DAY.isoformat()),
                                      note="said he prefers the warm bulb",
                                      archive_rows=[])
    body = messages[1]["content"]
    assert body.startswith(f"Day: {DIGEST['day_summary']}")
    assert "Events: Ryan fixed the hall light" in body
    assert "said he prefers the warm bulb" in body
    assert "not necessarily about this person" in messages[0]["content"]


def test_curation_adds_drops_and_trims(store):
    """[s7] "adds deduped by text; dropped facts archived as `curated`;
    summary[:200]; notes trimmed to the last 3"."""
    record = people.new_record("sam", date=DAY.isoformat())
    people.add_fact(record, "old fact", kind="life", provenance="observed",
                    date=DAY.isoformat())
    record["notes"] = [{"text": f"note {i}"} for i in range(6)]
    added, dropped = people.apply_curation(record, {
        "add": [{"text": "plays the trombone", "kind": "trait", "provenance": "observed"}],
        "drop": [record["facts"][0]["id"]],
        "summary": "x" * 400,
    }, date=DAY.isoformat())
    assert added == 1
    assert [d["archived_as"] for d in dropped] == ["curated"]
    assert [f["text"] for f in record["facts"]] == ["plays the trombone"]
    assert len(record["summary"]) == people.SUMMARY_CHARS
    assert len(record["notes"]) == people.NOTES_KEEP


def test_the_nightly_pass_is_mechanical_when_the_model_fails(store):
    """[s7] "people_run false if any person's model call failed; run continues
    mechanically" -- "degrades to decay-only"."""
    enrol(store, "ryan")
    outcome = people.nightly(store, ctx(None), DAY)
    assert outcome["ok"] is True and outcome["people_run"] is False
    record = people.load(store)["people"]["ryan"]
    assert record["last_seen"] == DAY.isoformat()
    assert record["familiarity"] > people.PRIMARY_FAMILIARITY   # seen: it grew
    assert "relationships" in becoming.load_row(store)["integrated"]
    assert "no opinions engine" in outcome["gap"]


def test_the_whole_pass_grows_the_visitor_it_saw_and_decays_the_one_it_did_not(store):
    """[D3] the bug, end to end: the person the digest is about was seen on the
    digest's date, and the one who was not seen decays."""
    enrol(store, "ryan", seen=at(13))
    state = people.empty_state()
    absent = people.new_record("sam", date="2026-08-01")
    absent.update(familiarity=0.8, familiarity_at="2026-08-01", last_seen="2026-08-01")
    state["people"] = {"sam": absent}
    people.save(store, state)

    people.nightly(store, ctx(Gateway({"add": [], "drop": [], "summary": "the one here"})),
                   DAY)
    rows = people.load(store)["people"]
    assert rows["ryan"]["familiarity"] > 0.3 and rows["ryan"]["last_seen"] == DAY.isoformat()
    assert rows["sam"]["familiarity"] < 0.8
    assert rows["sam"]["status"] == "dormant"        # 36 days absent


def test_cadence_is_recomputed_every_run(store):
    """[s7] "`cadence_days` from `person_arrival_events(90)` every run"."""
    enrol(store, "ryan")
    for day in (1, 3, 5):
        snapshot(store, [], at(8, day=date(2026, 9, day)))
        snapshot(store, ["ryan"], at(9, day=date(2026, 9, day)))
    people.nightly(store, ctx(None), DAY)
    assert people.load(store)["people"]["ryan"]["cadence_days"] == 2.0


def test_the_c1_to_b2_seam_seeds_one_curiosity_under_the_shared_key(store):
    """[s7] "a non-primary person seen in the last 3 days with <3 facts and no
    `person:<name>` curiosity seeds one (salience 0.5, observe)".

    The row is `curiosity.<slug>` -- `note_curiosity`'s own key, because
    `docs/contracts/store.md` says "the model's questions and the mind's must
    be one set or `HOOKS:` shows half of them".
    """
    record = people.new_record("sam", date=DAY.isoformat())
    key = people.seam_curiosity(store, record, date=DAY.isoformat())
    assert key is not None and key.startswith("curiosity.")
    row = store.get("state", key)["json"]
    assert row["topic"] == "person:sam" and row["salience"] == 0.5
    assert row["resolve_via"] == "observe" and row["status"] == "open"
    assert people.seam_curiosity(store, record, date=DAY.isoformat()) is None   # once

    ryan = people.new_record("ryan", date=DAY.isoformat())
    assert people.seam_curiosity(store, ryan, date=DAY.isoformat()) is None     # primary
    for i in range(3):
        people.add_fact(record, f"fact {i}", kind="life", provenance="observed",
                        date=DAY.isoformat())
    known = people.new_record("kim", date=DAY.isoformat())
    known["facts"] = list(record["facts"])
    assert people.seam_curiosity(store, known, date=DAY.isoformat()) is None    # ≥3 facts
    stale = people.new_record("kim", date=DAY.isoformat())
    stale["last_seen"] = "2026-08-01"
    assert people.seam_curiosity(store, stale, date=DAY.isoformat()) is None    # >3 days


def test_the_taste_exemption_reads_the_taste_store(store):
    """[s7] the fact-decay exemption's word list is taste's keys, labels and
    keywords (M5)."""
    state = taste_engine.load(store)
    taste_engine.note(state, "trombones", "topic", 0.8, "verdict", now=at(12),
                      keywords=["brass"])
    taste_engine.save(store, state)
    enrol(store, "sam")
    record = people.new_record("sam", date=DAY.isoformat())
    people.add_fact(record, "plays the trombones", kind="state", provenance="observed",
                    date="2026-06-01")
    people.save(store, {"version": 2, "people": {"sam": record}, "forgotten": []})
    people.nightly(store, ctx(None), DAY)
    assert [f["text"] for f in people.load(store)["people"]["sam"]["facts"]] \
        == ["plays the trombones"]


def test_show_is_the_l1_card_and_never_the_archive(store):
    """[s7] "L0 `summary`; L1 `show` card; L2 `facts`; L3 archive, never
    auto-surfaced"."""
    record = people.new_record("sam", date=DAY.isoformat())
    people.add_fact(record, "likes tea", kind="pref", provenance="stated",
                    date=DAY.isoformat())
    people.save(store, {"version": 2, "people": {"sam": record}, "forgotten": []})
    people.save_archive(store, {"archive": {"sam": [{"text": "an archived fact"}]}})
    card = people.show(store, "sam")
    assert card["facts"] == ["likes tea"]
    assert "an archived fact" not in str(card)
    assert set(card) == {"name", "display", "status", "familiarity", "warmth", "summary",
                         "cadence_days", "last_seen", "facts"}


def test_forget_purges_the_archive_only_when_asked(store):
    """[s7] "per-fact (archive kept unless `--purge`) or whole person (record +
    archive purged, tombstoned)"."""
    people.save(store, {"version": 2, "people": {"sam": people.new_record(
        "sam", date=DAY.isoformat())}, "forgotten": []})
    people.save_archive(store, {"archive": {"sam": [{"text": "x"}]}})
    people.forget(store, "sam")
    assert people.load_archive(store)["archive"]["sam"] == [{"text": "x"}]
    people.forget(store, "sam", purge=True)
    assert "sam" not in people.load_archive(store)["archive"]
