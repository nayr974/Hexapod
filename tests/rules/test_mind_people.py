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


def roster_key(*, label=None, pid=None, track_id="t1") -> str:
    """A roster key from perception's own writer, for the state described.

    Built through a real `Track` rather than a stand-in: a hand-written stub of a
    writer's type is how one added field broke seven test files at once (task 112
    C.13), and here the stub would be hiding the very vocabulary under test.
    """
    from perception.people import STATUS_KNOWN, entity_key
    from perception.track import Track

    track = Track(track_id=track_id, bbox=(0.0, 0.0, 1.0, 1.0),
                  first_seen=0.0, last_seen=1.0)
    if label is not None:
        track.status, track.label = STATUS_KNOWN, label
    if pid is not None:
        track.pid = pid
    #: `entity_key` takes the caller's clock (task 149: the top rung asks
    #: `carried_identity(now)`), and this track's own `last_seen` is the only
    #: instant this fixture has. It was never `known`-then-lost, so there is no
    #: linger to be in and the answer is the label or the pid either way.
    return entity_key(track, track.last_seen)


def enrol(store, name: str, *, seen: float | None = None) -> None:
    """A `person` entity, which is the port's `identity_last_seen` key.

    **THE KEY COMES FROM PERCEPTION'S OWN WRITER** (task 137 E1.1). This helper used
    to write `person:<name>`, a form perception NEVER writes -- its three are
    `id:<name>`, `anon:<pid>` and `tr:<track_id>` (`perception/people.py:378`,
    `entity_key`; the `entities` schema comment says the same). It did not matter to
    the readers in this file, which all go through `slug(label or key)` and so see
    "ryan" either way, and that is exactly why it survived: an invented key form is
    invisible until something RETURNS the key. `people.roster_key_for` does, so the
    helper is rebuilt on the writer rather than left as a trap for its first reader.
    """
    store.set("entities", roster_key(label=name),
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
    #: BRIEF 540: `inferred`, which `remember_fact` offers, ranks below observed.
    assert people.PROVENANCE_SALIENCE == {"stated": 0.9, "observed": 0.6,
                                          "inferred": 0.45, "speculated": 0.3}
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
                        "provenance": "stated", "pin": False, "valid_until": None,
                        #: BRIEF 569: the run of the turn that wrote it, as
                        #: `remember_fact` writes it -- a row on a person's
                        #: record is stated by him and cited.
                        "run_id": "run-sam"}},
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


# ============================================== TASK 137 E1.1: the resolver
#
# THE TWO PERSON VOCABULARIES MEET HERE, and nowhere else: this package's is
# `slug(name)` and the social layer's is the roster key. Every key in these tests
# is built by calling PERCEPTION'S OWN `entity_key`, the function that writes them
# (`perception/people.py:378`), rather than typed -- because the whole fault this
# task exists to avoid is a key somebody built by hand.
#
# NOTE ON THE `enrol` HELPER ABOVE: it writes the key `person:<name>`, which is a
# form perception NEVER writes (its three are `id:`, `anon:` and `tr:`). That did
# not matter to `enrolled`, which only ever reads `slug(label or key)` -- but it
# matters to a function that RETURNS the key, so these tests do not reuse it.


def person_row(store, key: str, *, label: str | None) -> None:
    """One `entities` person row, through the store API perception itself calls."""
    payload = {"kind": "person", "last_seen": iso(at(13))}
    if label is not None:
        payload["label"] = label
    store.set("entities", key, payload, writer="perception")


def test_the_ROSTER_KEY_FORMS_are_PERCEPTIONS_OWN_and_not_typed_here():
    """The control for every test below: if `entity_key` changed, these would too.

    `id:<name>` else `anon:<pid>` else `tr:<track_id>`, which the `entities` schema
    comment states independently ("the key is `id:<name>` once the person is named
    and `anon:<pid>` only while they are a stranger").
    """
    assert roster_key(label="Ryan") == "id:Ryan"
    assert roster_key(pid="ff44aa") == "anon:ff44aa"
    assert roster_key(track_id="t9") == "tr:t9"


def test_EXACTLY_ONE_KEY_resolves_and_the_reason_is_EMPTY(store):
    """The ordinary case. The key carries the label AS WRITTEN, which is why
    `"id:" + slug(name)` would have been wrong even here: it would have produced
    `id:ryan` against a row keyed `id:Ryan`."""
    person_row(store, roster_key(label="Ryan"), label="Ryan")
    key, why = people.roster_key_for(store, "ryan")
    assert key == "id:Ryan" and why == ""
    #: And the slug is matched case- and punctuation-insensitively, because that is
    #: what `slug` does for every other reader of this table.
    assert people.roster_key_for(store, "RYAN")[0] == "id:Ryan"
    assert people.roster_key_for(store, "Ryan ")[0] == "id:Ryan"


def test_A_NAME_WITH_TWO_KEYS_resolves_to_NOTHING_with_a_reason(store):
    """**The untidy fixture, and the one the whole task turns on.** `entities.key`
    is UNIQUE, so `id:Ryan` and `id:ryan` are two rows with one slugged name --
    which is what a rekey in flight leaves behind, and what a household sharing a
    name looks like. Picking one would be the invented join with a tidier signature;
    "the robot does not know which of you is meant" is the honest answer."""
    person_row(store, "id:Ryan", label="Ryan")
    person_row(store, "id:ryan", label="ryan")
    assert people.roster_keys_for(store, "ryan") == ["id:Ryan", "id:ryan"]
    key, why = people.roster_key_for(store, "ryan")
    assert key is None and why == "ambiguous_roster_key"


def test_A_NAME_WITH_NO_KEY_resolves_to_NOTHING_with_a_DIFFERENT_reason(store):
    """Two refusals, two names, because a census must tell them apart: a ritual
    about somebody the roster has never seen is not a ritual about nobody."""
    person_row(store, roster_key(label="Sam"), label="Sam")
    key, why = people.roster_key_for(store, "ryan")
    assert key is None and why == "no_roster_key"


def test_an_ANON_KEY_WITH_NO_NAME_is_not_matched_by_a_NAME_lookup(store):
    """The third untidy fixture. A nameless row has no name, and matching it through
    `slug(key)` -- which is what `enrolled` does for its own purposes, giving
    `"anon ff44aa"` -- would be matching a KEY against a NAME: the invented join in
    miniature, inside the function written to refuse it."""
    person_row(store, roster_key(pid="ff44aa"), label=None)
    assert people.roster_keys_for(store, "anon ff44aa") == []
    assert people.roster_keys_for(store, "anon:ff44aa") == []
    assert people.roster_key_for(store, "ff44aa") == (None, "no_roster_key")
    #: And once somebody names that stranger, the NAME resolves -- to the key the
    #: row actually has, which is still the `anon:` one until perception rekeys it.
    person_row(store, "anon:ff44aa", label="Sam")
    assert people.roster_key_for(store, "sam") == ("anon:ff44aa", "")


def test_a_TRACK_KEY_is_never_a_person_even_if_something_labelled_it(store):
    """`tr:` is a track, and `room.py` refuses to persist one as an entity ("a
    tombstone the minute it is written"). Excluded here rather than relied upon to
    be absent -- a guard on one path is where the other path's bypass goes to die
    (the 90 `tr:` rows that reached the table through `_departed_rows`)."""
    person_row(store, roster_key(track_id="t7"), label="Ryan")
    assert people.roster_keys_for(store, "ryan") == []


def test_a_TOMBSTONED_name_resolves_to_NOTHING(store):
    """`forgotten` is this package's "do not build a relationship with this person",
    and a ritual aimed at them would be exactly that. The state is passed in, as
    `enrolled` takes it, rather than re-read here."""
    person_row(store, "id:Ryan", label="Ryan")
    state = {"forgotten": ["Ryan"]}
    assert people.roster_key_for(store, "ryan", state=state) == (None, "no_roster_key")
    #: And without the tombstone list it still resolves, so the test above is about
    #: the tombstone and not about the row.
    assert people.roster_key_for(store, "ryan")[0] == "id:Ryan"


def test_an_EMPTY_NAME_asks_nothing_of_the_roster(store):
    person_row(store, "id:Ryan", label="Ryan")
    for empty in ("", None, "   ", "!!!"):
        assert people.roster_keys_for(store, empty) == [], empty


def test_an_UNREADABLE_roster_resolves_to_NOTHING_rather_than_raising(store):
    """A reading never costs a decision; the caller gets `no_roster_key`, which is
    the untargeted act, not a crash in a nightly faculty."""

    class _Broken:
        def query(self, *a, **k):
            raise RuntimeError("the entities table is gone")

    assert people.roster_keys_for(_Broken(), "ryan") == []
    assert people.roster_key_for(_Broken(), "ryan") == (None, "no_roster_key")
