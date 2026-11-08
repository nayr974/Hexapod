"""BRIEF 396: a null observation is not an activity.

The 2b read of 2026-11-07: SEV's DOING line "No activity observed." was minted
as a NOVEL activity (`seen_activity.novel` row 5145567 at 20:50Z, phrase
"activity observed" -- the "no" is not a content word, so the normaliser kept
the two words that say nothing happened), its curiosity drove the 21:13Z
wordless glance (`social.act` 5149458) and stood as
`/health.social.last_bid_cause`. The same live ledger also held two more of
the class from that morning: 5045708 ("No specific activity is visible in the
room.") and 5048282 ("NONE").

Built: (1) the ledger refuses the empty gist before the lexical vote and counts
it as `today.null`; (2) no candidate, no scene arming and no `last_bid` cause
comes from a null observation; (3) a row already written is RETRACTED, never
deleted: a `seen_activity.retract` row supersedes it, its minted curiosity is
archived as `retracted`, and the usual-activity table (`known`) no longer
carries its phrase. Perception emits no null class for DOING (free text from
the VLM), so the mind's normalisation is the one place (brief item 3).

Every `room_now.doing` here goes through the REAL `SevStage.fold`, 381's
helpers; every instant is derived from a seeded row.
"""

from __future__ import annotations

import json as _json
from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import last_bid
from brain.store import Store
from mind.common import append_ledger, iso, local_date, read_state

from mind import curiosity
from mind import seen_activity as sa
from tests.rules.test_381_what_is_usual import doing, observe, rows, seeded_noon, sight

NULL_TEXT = "No activity observed."


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-396.db") as handle:
        yield handle


def _activity_curiosities(store) -> list[tuple[str, dict[str, Any]]]:
    return [(k, r) for k, r in curiosity.open_rows(store)
            if str(r.get("origin")) == sa.MINT_ORIGIN]


def test_no_activity_observed_twice_inside_the_ttl_mints_nothing(store):
    """WHAT REDS THIS (pre-396): the second describe confirms phrase
    "activity observed", the votes find nothing like it, and it is NOVEL with
    a curiosity minted -- row 5145567 exactly."""
    noon = seeded_noon(store)
    first = observe(store, NULL_TEXT, noon)
    second = observe(store, NULL_TEXT, noon + 60.0)
    assert noon + 60.0 - noon < sa.PENDING_TTL_S
    assert first["reason"] == sa.NULL and second["reason"] == sa.NULL
    assert rows(store, sa.EVENT_NOVEL) == []
    assert _activity_curiosities(store) == []
    day = read_state(store, sa.DAY_STATE)
    assert sa.known(read_state(store, sa.LEDGER_STATE) or {}, day) == {}
    assert day["pending"] == {}
    #: Counted, never confirmed: `null` is not `observed`.
    assert day["today"]["null"] == 2
    assert day["today"]["observed"] == 0 and day["today"]["confirmed"] == 0


@pytest.mark.parametrize("text", [
    "nothing much", "NONE", "No specific activity is visible in the room.",
    "No ongoing activity visible.", "Nobody is at the desk.",
    "Activity not observed.", "The room is empty.", "unknown",
])
def test_the_null_class_mints_nothing(store, text):
    """"nothing much" and the live morning's wordings, each twice."""
    noon = seeded_noon(store)
    room = [{"doing": doing(text, noon + i * 30.0)} for i in range(2)]
    for i, r in enumerate(room):
        r["doing"]["text"] = text
        sa.tick(store, noon + i * 30.0 + 1.0, room=r)
    assert rows(store, sa.EVENT_NOVEL) == []
    assert _activity_curiosities(store) == []
    assert sa.is_null(text)
    assert read_state(store, sa.DAY_STATE)["today"]["null"] == 2


@pytest.mark.parametrize("text", [
    "Typing on a laptop.", "Drinking from a blue bottle.",
    "Holding a silver travel mug", "Sitting at a desk, looking at a screen.",
])
def test_a_real_doing_is_not_null(text):
    assert not sa.is_null(text)


def test_a_real_activity_still_mints_after_two_observations(store):
    """A null describe between the two does not break the confirm, is not a
    second observation of anything, and is counted on its own."""
    noon = seeded_noon(store)
    assert observe(store, "Juggling three oranges.", noon)["reason"] == "pending"
    assert observe(store, NULL_TEXT, noon + 20.0)["reason"] == sa.NULL
    got = observe(store, "Juggling three oranges!", noon + 40.0)
    assert got["reason"] == sa.NOVEL and got["surfaced"] is True and got["minted"]
    assert len(rows(store, sa.EVENT_NOVEL)) == 1
    today = read_state(store, sa.DAY_STATE)["today"]
    assert (today["observed"], today["null"], today[sa.NOVEL]) == (2, 1, 1)


def _pre_396_mint(store, now: float) -> str:
    """The curiosity the pre-396 tick minted for row 5145567, through the same
    writer and arguments (`seen_activity._mint`)."""
    out = curiosity.add(store, sa.mint_question(NULL_TEXT, ""), now=now,
                        about="activity-activity-observed",
                        resolve_via="ask him or watch", salience=sa.MINT_SALIENCE,
                        origin=sa.MINT_ORIGIN)
    assert out["action"] == "added"
    return str(out["key"])


def _seed_5145567(store, now: float) -> tuple[int, str]:
    """Row 5145567 as the live ledger holds it, its day-bucket entry, its
    minted curiosity and the `last_bid` its glance left. Returns (id, key)."""
    from mind.rhythm import cell_key

    key = _pre_396_mint(store, now)
    cell = cell_key(now)
    phrase = "activity observed"
    row_id = append_ledger(store, sa.LEDGER_SOURCE, {
        "event": sa.EVENT_NOVEL, "at": round(now, 3), "ts": iso(now), "phrase": phrase,
        "cell": cell, "key": sa.entry_key(phrase, cell), "text": NULL_TEXT, "who": None,
        "count": 2, "votes": 3, "today": 4, "cap": 8, "minted": key,
        "reason": sa.raise_text(sa.EVENT_NOVEL, NULL_TEXT, "")}, writer=sa.WRITER)
    assert isinstance(row_id, int)
    store.set("state", sa.DAY_STATE, {"json": {
        "v": sa.STATE_VERSION, "last_doing_ts": "", "pending": {}, "aliases": {},
        "today": {"date": local_date(now)},
        "days": {local_date(now): {sa.entry_key(phrase, cell): {
            "phrase": phrase, "cell": cell, "count": 2, "first_seen": now,
            "last_seen": now, "who": {}}}}}}, writer=sa.WRITER)
    store.set("state", last_bid.STATE_KEY, {"json": {
        "at": round(now + 60.0, 3), "ts": iso(now + 60.0), "rung": 2, "kind": "composed",
        "who": None, "want": "", "said": "", "origin": "", "agenda_id": "",
        "topic_key": "", "delivered": True, "taken_up": False, "taken_up_at": None,
        "taken_up_run": None, "state": "cause",
        "cause": {"kind": "curiosity", "source": key, "why": "activity-activity-observed",
                  "value": 3.9911, "cost": 3.7441, "pressure": 0.0, "act_p": 3.9911,
                  "empty_bid": 0.7441, "opening": "attentive_episode",
                  "empty_bid_step": 0}}}, writer=last_bid.WRITER)
    return row_id, key


def test_no_candidate_is_written_from_a_null_cause(store):
    """WHAT REDS THIS (pre-396): the open curiosity is a rung-2 candidate
    (the 21:13Z glance), `last_bid.record` keeps its cause, and the newest
    lifecycle row arms `scene_change` with it (the 20:51Z scene pass)."""
    noon = seeded_noon(store)
    row_id, key = _seed_5145567(store, noon)
    assert key not in [c.why for c in curiosity.candidates(store, noon + 30.0)]
    assert key not in [a["key"] for a in curiosity.armed(store, noon + 30.0, limit=10)]
    before = last_bid.read(store)
    act = {"delivered": True, "kind": "composed", "rung": 2, "who": None, "want": "",
           "ts": iso(noon + 90.0),
           "cause": {"kind": "curiosity", "source": key, "why": "activity-activity-observed"}}
    assert last_bid.record(store, act, at=noon + 90.0) is None
    assert last_bid.read(store) == before
    #: The scene trigger does not take it as its newest activity.
    assert il.newest_activity_raise(store) is None
    #: A real activity's curiosity is still a candidate.
    real = curiosity.add(store, sa.mint_question("Juggling three oranges.", ""),
                         now=noon, about="activity-juggling-three-oranges",
                         salience=sa.MINT_SALIENCE, origin=sa.MINT_ORIGIN)
    assert real["key"] in [c.why for c in curiosity.candidates(store, noon + 30.0)]


def _ledger_row(store, row_id: int) -> dict[str, Any]:
    found = [r for r in store.query("ledger", where={"source": sa.LEDGER_SOURCE})
             if r["id"] == row_id]
    assert len(found) == 1
    return found[0]


def test_the_retract_row_for_a_seeded_5145567(store):
    """WHAT REDS THIS (pre-396): nothing retracts; the row, the open
    curiosity, the known phrase and the health cause all stand."""
    noon = seeded_noon(store)
    row_id, key = _seed_5145567(store, noon)
    original = _ledger_row(store, row_id)
    real = sight(store, "Repotting the fern.", noon + 120.0)
    assert real["reason"] == sa.NOVEL
    #: A minute tick with nobody in frame still sweeps.
    got = sa.tick(store, noon + 300.0, room={})
    assert got["reason"] == "no_doing"
    retracts = rows(store, sa.EVENT_RETRACT)
    assert len(retracts) == 1
    r = retracts[0]
    assert r["retracts"] == row_id and r["retracted_event"] == sa.EVENT_NOVEL
    assert r["phrase"] == "activity observed" and r["minted"] == key
    assert r["why"] == sa.RETRACT_WHY_NULL
    #: NEVER DELETED, NEVER EDITED.
    assert _ledger_row(store, row_id) == original
    #: Its curiosity is archived as retracted and names the retraction.
    cur = store.get("state", key)["json"]
    assert cur["status"] == "archived" and cur["archived_why"] == "retracted"
    retract_id = [x["id"] for x in store.query("ledger", where={"source": sa.LEDGER_SOURCE})
                  if x["json"].get("event") == sa.EVENT_RETRACT][0]
    assert cur["retracted_by"] == retract_id
    drops = [x["json"] for x in store.query("ledger", where={"source": "memory"})
             if x["json"].get("event") == "curiosity.drop"]
    assert [d["kind"] for d in drops] == ["retracted"]
    #: The usual-activity table no longer carries it; the real one stands.
    day = read_state(store, sa.DAY_STATE)
    have = sa.known(read_state(store, sa.LEDGER_STATE) or {}, day)
    assert "activity observed" not in have and "repotting fern" in have
    #: ...and the sighting itself is kept, marked, not removed.
    assert any(e["phrase"] == "activity observed"
               for b in day["days"].values() for e in b.values())
    assert "activity observed" in day["retracted"]["phrases"]
    #: /health.social.last_bid_cause no longer names it.
    cause = last_bid.cause_health(store)
    assert tuple(cause) == last_bid.CAUSE_HEALTH_FIELDS
    assert cause["state"] is None and cause["source"] is None and cause["why"] is None
    assert cause["retracted"] == retract_id
    #: IDEMPOTENT: the next tick, and a restart's, write nothing more.
    sa.tick(store, noon + 360.0, room={})
    assert len(rows(store, sa.EVENT_RETRACT)) == 1
    assert len([x for x in store.query("ledger", where={"source": "memory"})
                if x["json"].get("event") == "curiosity.drop"]) == 1
    #: The real activity's novel row is untouched by the sweep.
    assert [n["phrase"] for n in rows(store, sa.EVENT_NOVEL)] == [
        "activity observed", "repotting fern"]
    health = sa.health(store, noon + 360.0)
    assert health["retracted"] == {"rows": 1, "curiosities": 1, "questions": 0,
                                   "phrases": 1, "v": sa.RETRACT_VERSION}


@pytest.mark.asyncio
async def test_the_health_count(store):
    """`/health.mind.activity.today.null` through the wiring, and the
    `retracted` block beside it."""
    noon = seeded_noon(store)
    box = [noon]
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: box[0])
    for at in (noon, noon + 30.0):
        store.set("state", "room_now", {"json": {"doing": doing(NULL_TEXT, at)}},
                  writer="perception.room")
        box[0] = at + 1.0
        await loop.tick_rhythm()
    health = loop.health()["activity"]
    assert set(health) == set(sa.HEALTH_FIELDS)
    assert "retracted" in sa.HEALTH_FIELDS and "null" in sa.TODAY_COUNTS
    assert health["today"]["null"] == 2 and health["today"]["observed"] == 0
    assert health["phrases"] == 0 and health["today"][sa.NOVEL] == 0
    assert health["retracted"]["rows"] == 0
    assert rows(store, sa.EVENT_NOVEL) == []
    assert _json.dumps(health)
