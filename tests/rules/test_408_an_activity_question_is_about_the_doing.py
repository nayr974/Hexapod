"""BRIEF 408: an activity question is about the doing, and a description of a
person is not an activity.

404's finding: the live "On my mind" carried the curiosity "Ryan was seen a
shirtless man with a beard and glasses wearing headphones sits at a desk for
the first time. What is it, and what is it for?" -- two defects in one row.
`seen_activity.mint_question` wrote 277's OBJECT template for an ACTIVITY (a
doing has no "what is it for"), and the phrase it was handed (lifecycle row
5068594) is a describer's sentence about a person, which 397's null class let
through as an activity.

Built: (1) one doing template, `seen_activity.DOING_QUESTION`; (2)
`is_description`, refused before the phrase is made and counted on
`/health.mind.seen_activity.refused_description`; (3) the rows already minted
of either shape retired through `curiosity.retire`, each with a ledger row,
none deleted, at `RETRACT_VERSION` 3; the renderer and the arm readers skip
them before the sweep has run.

Every `room_now.doing` goes through the REAL `SevStage.fold` (381's helpers);
every instant is derived from a seeded row.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.context.blocks import render_on_my_mind
from brain.context.prelude import on_my_mind_rows
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.common import append_ledger, iso, local_date, read_state

from mind import curiosity
from mind import seen_activity as sa
from tests.rules.test_381_what_is_usual import doing, observe, rows, seeded_noon, sight

#: 277's object template, as the pre-408 `mint_question` wrote it.
OBJECT_TAIL = "What is it, and what is it for?"
SHIRTLESS = "A shirtless man with a beard and glasses wearing headphones sits at a desk."


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-408.db") as handle:
        yield handle


def _activity_curiosities(store) -> list[tuple[str, dict[str, Any]]]:
    return [(k, r) for k, r in curiosity.open_rows(store)
            if str(r.get("origin")) == sa.MINT_ORIGIN]


# ==========================================================================
# 1. the question fits its subject


def test_an_activity_mints_the_doing_question_not_the_object_one(store):
    """WHAT REDS THIS (pre-408): the mint reads "Ryan was seen reading at the
    desk for the first time. What is it, and what is it for?"."""
    noon = seeded_noon(store)
    got = sight(store, "Reading at the desk.", noon)
    assert got["reason"] == sa.NOVEL and got["minted"]
    question = store.get("state", got["minted"])["json"]["question"]
    assert question == ("Ryan was reading at the desk for the first time I've seen. "
                        "What was that about?")
    assert "what is it for" not in question.lower()
    assert sa.mint_question("Holding a silver travel mug", "") == (
        "Someone was holding a silver travel mug for the first time I've seen. "
        "What was that about?")


def test_the_subject_is_spelled_as_the_people_record_spells_it(store):
    """The roster's label, not the slug the actor carried."""
    noon = seeded_noon(store)
    store.set("entities", "id:ryan", {"kind": "person", "label": "Ryan"},
              writer="perception.roster")
    first = observe(store, "Tuning the guitar.", noon, name="ryan")
    assert first["reason"] == "pending"
    got = observe(store, "Tuning the guitar.", noon + 30.0, name="ryan")
    assert got["reason"] == sa.NOVEL and got["minted"]
    question = store.get("state", got["minted"])["json"]["question"]
    assert question.startswith("Ryan was tuning the guitar for the first time I've seen.")


# ==========================================================================
# 2. a description is not a doing


@pytest.mark.parametrize("text", [
    "a shirtless man with a beard", "A man in a grey hoodie.", SHIRTLESS,
    "A man with a beard and headphones is sitting at a desk, looking at a screen.",
    "Bearded man wearing glasses", "a young woman in a red dress",
])
def test_a_description_of_a_person_is_refused(text):
    assert sa.is_description(text)
    assert sa.refused_why(text) == sa.RETRACT_WHY_DESCRIPTION


@pytest.mark.parametrize("text", [
    "reading at the desk", "Using a computer mouse while wearing headphones.",
    "Holding a silver travel mug", "Typing on a keyboard at a desk",
    "sitting at a desk with a microphone and computer monitor",
    "Talking to a man on the phone", "Reading a book about a man in a boat",
])
def test_a_doing_is_not_a_description(text):
    assert not sa.is_description(text)


def test_a_shirtless_man_with_a_beard_mints_nothing_and_is_counted(store):
    """WHAT REDS THIS (pre-408): two describes confirm "shirtless man beard",
    the votes find nothing like it, and it is NOVEL with a curiosity minted
    and a lifecycle row the scene trigger raises on."""
    noon = seeded_noon(store)
    first = observe(store, "a shirtless man with a beard", noon)
    second = observe(store, "a shirtless man with a beard", noon + 30.0)
    assert first["reason"] == sa.DESCRIPTION and second["reason"] == sa.DESCRIPTION
    assert rows(store, sa.EVENT_NOVEL) == []
    assert _activity_curiosities(store) == []
    assert il.newest_activity_raise(store) is None
    day = read_state(store, sa.DAY_STATE)
    assert day["pending"] == {}
    assert day["today"][sa.DESCRIPTION] == 2 and day["today"]["observed"] == 0
    assert sa.seen_activity_health(store, noon + 60.0) == {
        "refused_description": 2, "refused_description_today": 2}


def test_reading_at_the_desk_still_mints(store):
    noon = seeded_noon(store)
    got = sight(store, "reading at the desk", noon)
    assert got["reason"] == sa.NOVEL and got["surfaced"] is True and got["minted"]
    assert [n["phrase"] for n in rows(store, sa.EVENT_NOVEL)] == ["reading desk"]


@pytest.mark.asyncio
async def test_the_health_path(store):
    """`/health.mind.seen_activity.refused_description` through the wiring."""
    noon = seeded_noon(store)
    box = [noon]
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: box[0])
    for at in (noon, noon + 30.0):
        store.set("state", "room_now", {"json": {"doing": doing("A man in a grey hoodie.", at)}},
                  writer="perception.room")
        box[0] = at + 1.0
        await loop.tick_rhythm()
    health = loop.health()
    assert health["seen_activity"]["refused_description"] == 2
    assert health["activity"]["today"][sa.DESCRIPTION] == 2


# ==========================================================================
# 3. the rows already minted are retired, never deleted


def _old_mint(store, text: str, who: str, phrase: str, now: float) -> str:
    """The curiosity the pre-408 tick minted, through the same writer."""
    question = (f"{who or 'Someone'} was seen {text.rstrip('.').lower()} for the first "
                f"time. {OBJECT_TAIL}")
    out = curiosity.add(store, question, now=now, about=f"activity-{phrase.replace(' ', '-')}",
                        resolve_via="ask him or watch", salience=sa.MINT_SALIENCE,
                        origin=sa.MINT_ORIGIN)
    assert out["action"] == "added"
    return str(out["key"])


def _novel_row(store, text: str, phrase: str, minted: str, now: float) -> int:
    from mind.rhythm import cell_key

    cell = cell_key(now)
    row_id = append_ledger(store, sa.LEDGER_SOURCE, {
        "event": sa.EVENT_NOVEL, "at": round(now, 3), "ts": iso(now), "phrase": phrase,
        "cell": cell, "key": sa.entry_key(phrase, cell), "text": text, "who": "Ryan",
        "count": 2, "votes": 3, "today": 1, "cap": 8, "minted": minted,
        "reason": sa.raise_text(sa.EVENT_NOVEL, text, "Ryan")}, writer=sa.WRITER)
    assert isinstance(row_id, int)
    return row_id


def _seed_live_shapes(store, now: float) -> dict[str, Any]:
    """The live store's shapes on 2026-11-08: a description row (5068594) with
    its open object-question curiosity, a real doing (5057081) with its open
    object-question curiosity, an object-question curiosity already archived
    over the budget, and the day row with 397's sweep (v2) done."""
    shirt_phrase = "shirtless man beard glasses wearing headphones sits desk"
    shirt_key = _old_mint(store, SHIRTLESS, "Ryan", shirt_phrase, now)
    shirt_id = _novel_row(store, SHIRTLESS, shirt_phrase, shirt_key, now)
    mug_key = _old_mint(store, "Holding a silver travel mug", "Someone",
                        "holding silver travel mug", now + 1.0)
    mug_id = _novel_row(store, "Holding a silver travel mug", "holding silver travel mug",
                        mug_key, now + 1.0)
    mouse_key = _old_mint(store, "Using a computer mouse while wearing headphones.", "Ryan",
                          "using computer mouse", now + 2.0)
    mouse_row = store.get("state", mouse_key)["json"]
    store.set("state", mouse_key, {"json": {**mouse_row, "status": "archived",
                                            "archived_why": "over the durable budget (8)"}},
              writer="mind.residents")
    store.set("state", sa.DAY_STATE, {"json": {
        "v": sa.STATE_VERSION, "last_doing_ts": "", "pending": {}, "aliases": {},
        "today": {"date": local_date(now)}, "days": {},
        "retracted": {"v": 2, "phrases": [], "rows": {}, "curiosities": 2,
                      "at": iso(now)}}}, writer=sa.WRITER)
    return {"shirt": (shirt_id, shirt_key), "mug": (mug_id, mug_key),
            "mouse": mouse_key}


def _ledger(store) -> dict[int, Any]:
    return {r["id"]: r["json"] for r in store.query("ledger", order="id asc")}


def test_the_retirement_leaves_the_rows_and_writes_their_ledger_lines(store):
    """WHAT REDS THIS (pre-408): the sweep is done at v2, so nothing retires
    either shape; the two open object questions stay open and rendered."""
    noon = seeded_noon(store)
    seeded = _seed_live_shapes(store, noon)
    live = sight(store, "Repotting the fern.", noon + 120.0)
    assert live["reason"] == sa.NOVEL and live["minted"]
    before = _ledger(store)
    got = sa.tick(store, noon + 300.0, room={})
    assert got["reason"] == "no_doing"
    after = _ledger(store)
    #: NOTHING DELETED, NOTHING EDITED: every row before is there, unchanged.
    assert {k: after[k] for k in before} == before
    shirt_id, shirt_key = seeded["shirt"]
    mug_id, mug_key = seeded["mug"]
    #: The description row is superseded by a retract row, 396's shape.
    retracts = rows(store, sa.EVENT_RETRACT)
    assert [(r["retracts"], r["why"]) for r in retracts] == [
        (shirt_id, sa.RETRACT_WHY_DESCRIPTION)]
    #: The object questions on a real doing get one retire row each; the real
    #: doing's lifecycle row is not retracted.
    retired = rows(store, sa.EVENT_RETIRE_QUESTION)
    assert sorted(r["curiosity"] for r in retired) == sorted([mug_key, seeded["mouse"]])
    assert all(r["why"] == sa.RETIRE_WHY_OBJECT_QUESTION for r in retired)
    assert mug_id not in [r["retracts"] for r in retracts]
    for key in (shirt_key, mug_key):
        row = store.get("state", key)["json"]
        assert row["status"] == "archived" and row["archived_why"] == sa.RETRACT_DROP_KIND
        assert isinstance(row["retracted_by"], int)
    #: The one already archived keeps its own reason and gains the stamp.
    mouse = store.get("state", seeded["mouse"])["json"]
    assert mouse["archived_why"] == "over the durable budget (8)"
    assert isinstance(mouse["retracted_by"], int)
    #: curiosity's own drop row for each open one.
    drops = [r for r in after.values() if r.get("event") == "curiosity.drop"]
    assert [d["kind"] for d in drops] == ["retracted", "retracted"]
    #: The doing-template mint stands.
    assert [k for k, _ in _activity_curiosities(store)] == [live["minted"]]
    health = sa.health(store, noon + 300.0)["retracted"]
    assert (health["rows"], health["curiosities"], health["questions"], health["v"]) == (
        1, 3, 2, sa.RETRACT_VERSION)
    #: IDEMPOTENT.
    sa.tick(store, noon + 360.0, room={})
    assert len(_ledger(store)) == len(after)


def test_the_renderer_shows_the_live_curiosity_and_not_the_retired_one(store):
    """WHAT REDS THIS (pre-408): the open object question on an activity is an
    open curiosity and is rendered beside the live one, before any sweep."""
    noon = seeded_noon(store)
    seeded = _seed_live_shapes(store, noon)
    live = sight(store, "Repotting the fern.", noon + 120.0)
    #: No sweep tick: the readers refuse the shape on their own.
    text = render_on_my_mind(on_my_mind_rows(store), now=noon + 200.0, budget=None)
    assert text.count("\n- ") == 1, text
    assert "Repotting the fern" in text or "repotting the fern" in text
    assert "what is it for" not in text.lower()
    keys = [k for k, _ in _activity_curiosities(store)]
    assert keys == [live["minted"]]
    assert seeded["mug"][1] not in [a["key"] for a in curiosity.armed(store, noon + 200.0,
                                                                        limit=10)]
