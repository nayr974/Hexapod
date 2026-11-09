"""Brief 412: "On my mind" changes only when the mind does.

gx10-1, 2026-11-08 08:25Z-12:00Z: ten "On my mind" re-seals, one every 15 to
30 minutes, and EVERY one found the section's text changed. Read back from the
store (2026-11-09, read-only) the moving parts were two, neither of them the
mind changing its concerns:

  * the preoccupation faculty RE-WORDS a concern each time it reinforces it
    (`preoccupation._commit`: `hit["concern"] = text`), every 30 min under the
    same id, and resets its strength, which reordered a strongest-first list;
  * curiosities were carried newest first, so every loom/reverie musing minted
    (one every 15 to 30 min) took the musing slot from the one in the seal.

The section is inside the sealed prefix (turn-latency invariant 3), so each
of those cost the warm's re-prefill. 412:

  1. THE DIFF IS LOGGED: each re-seal writes one INFO line with the section's
     unified diff, bounded to 20 lines, and `/health.prelude.on_my_mind` keeps
     it as `last_diff` beside the `reseals` count.
  2. NOTHING IN THE SECTION TELLS THE TIME, and its order is the ledgers' own
     stable keys: a preoccupation by strength bucket then id, a curiosity by
     budget class then key; the seal's wording stands for a key it carries.
  3. THE RESEAL COMPARES WHAT MATTERS: the section, not the whole prelude.
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import time

import pytest
from brain.context.blocks import (
    ON_MY_MIND_DIFF_LINES,
    PREOCCUPATION_ALIVE_AT,
    PREOCCUPATION_HALF_LIFE_S,
    on_my_mind_diff,
    preoccupation_bucket,
    render_on_my_mind,
)
from brain.context.prelude import on_my_mind_rows, prelude_for_store
from brain.store import Store
from mind.common import write_state

from mind import curiosity, preoccupation, residents
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    _clocked,
    converse,
    sealed_brain,
)

DAY = PREOCCUPATION_HALF_LIFE_S


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _at(now: float) -> _dt.datetime:
    return _dt.datetime.fromtimestamp(now, _dt.UTC)


def concerns(store, *rows: tuple[str, str, float, float]) -> None:
    """`preoccupation._commit`'s row shape: (id, concern, strength, last)."""
    state = preoccupation.load(store)
    state["concerns"] = [{"id": ident, "concern": text, "beat_ids": ["m1", "m2"],
                          "strength": strength, "born": last, "last": last}
                         for ident, text, strength, last in rows]
    write_state(store, preoccupation.STATE, state, writer=preoccupation.WRITER)


def musing(store, arm_id: str, question: str, *, now: float) -> str:
    """The loom faculty's durable arm, through the one writer."""
    return residents.arm_curiosity(
        store, now=now, faculty=residents.KIND_LOOM, kind=residents.KIND_LOOM,
        arm_id=arm_id, question=question, watch_terms=["desk"], refractory_s=600.0,
        expires_in_s=5 * DAY)


A_OLD = "The briefing has not changed in three days."
A_NEW = "The briefing is still the same one it was three days ago."
B = "The lamp keeps being moved between the shelves."


# ==========================================================================
# 2. nothing in the section tells the time; the order is the stable keys
# ==========================================================================


def test_the_same_mind_rendered_at_two_times_is_byte_identical(store):
    """Thirty minutes on, the faculty has reinforced po-a in new words (its
    live habit). The same mind -- the same keys -- renders the same bytes."""
    now = time.time()
    concerns(store, ("po-a", A_OLD, 1.0, now - 20 * 3600), ("po-b", B, 1.0, now - 3600))
    curiosity.add(store, "Why does Ryan keep the blinds half closed?", now=now - 400)
    first = prelude_for_store(store, None, now=_at(now))
    assert A_OLD in first.on_my_mind and B in first.on_my_mind

    later = now + 1800
    concerns(store, ("po-a", A_NEW, 1.0, later), ("po-b", B, 1.0, now - 3600))
    again = prelude_for_store(store, None, now=_at(later),
                              on_my_mind_wording=first.on_my_mind_wording)
    assert again.on_my_mind == first.on_my_mind, (first.on_my_mind, again.on_my_mind)

    text = first.on_my_mind.lower()
    for word in ("ago", "minute", "hour", "strength", "score", "%", "since"):
        assert word not in text.replace("three days", ""), word


def test_the_order_is_the_bucket_then_the_id_never_the_float():
    now = 2_000_000.0
    payload = {"mind.preoccupation": {"concerns": [
        {"id": "po-b", "concern": B, "strength": 1.0, "last": now - 600},
        {"id": "po-a", "concern": A_OLD, "strength": 1.0, "last": now - 20 * 3600}]}}
    text = render_on_my_mind(payload, now=now, budget=None)
    assert text.index(A_OLD) < text.index(B), "both in the top bucket: by id"
    # po-a is reinforced and is now the stronger: nothing moves.
    payload["mind.preoccupation"]["concerns"][1].update(last=now)
    assert render_on_my_mind(payload, now=now, budget=None) == text


def test_a_strength_that_crosses_its_bucket_is_a_change():
    assert preoccupation_bucket(1.0) == 0
    assert preoccupation_bucket(0.5) == 0
    assert preoccupation_bucket(0.49) == 1
    assert preoccupation_bucket(PREOCCUPATION_ALIVE_AT) == 1
    assert preoccupation_bucket(PREOCCUPATION_ALIVE_AT - 0.01) is None
    now = 2_000_000.0
    payload = {"mind.preoccupation": {"concerns": [
        {"id": "po-a", "concern": A_OLD, "strength": 1.0, "last": now - 0.5 * DAY},
        {"id": "po-b", "concern": B, "strength": 1.0, "last": now - 0.1 * DAY}]}}
    before = render_on_my_mind(payload, now=now, budget=None)
    inside = render_on_my_mind(payload, now=now + 0.4 * DAY, budget=None)
    assert inside == before, "po-a decays 0.71 -> 0.54, inside the top bucket"
    crossed = render_on_my_mind(payload, now=now + 0.6 * DAY, budget=None)
    assert crossed != before and crossed.index(B) < crossed.index(A_OLD), \
        "po-a crosses 0.5 and falls below po-b"


# ==========================================================================
# 3. the re-seal compares what matters
# ==========================================================================


@pytest.mark.asyncio
async def test_a_decayed_strength_inside_its_bucket_does_not_reseal(store):
    """po-a is reinforced (strength back to 1.0, the strongest now) and re-worded,
    as the faculty does every 30 minutes: no re-seal."""
    now = time.time()
    concerns(store, ("po-a", A_OLD, 1.0, now - 20 * 3600), ("po-b", B, 1.0, now - 3600))
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    _clocked(brain)
    sealed = brain.assembler.prelude

    concerns(store, ("po-a", A_NEW, 1.0, now), ("po-b", B, 1.0, now - 3600))
    assert brain.mind_reseal.dirty
    result = await brain.mind_reseal.tick()
    assert result and result.get("reason") == "unchanged", result
    assert brain.mind_reseal.reseals == 0
    assert brain.assembler.prelude == sealed


@pytest.mark.asyncio
async def test_a_new_musing_does_not_take_the_carried_one_s_slot(store):
    """gx10-1 2026-11-08: a loom/reverie musing every 15 to 30 minutes."""
    now = time.time()
    musing(store, "loom-1a1b0000001", "The stillness at the desk mirrors my own rests.",
           now=now - 3600)
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    _clocked(brain)
    sealed = brain.assembler.prelude

    musing(store, "loom-1a1b0000002", "The lamp's return echoes the doze cycle.", now=now)
    result = await brain.mind_reseal.tick()
    assert result and result.get("reason") == "unchanged", result
    assert brain.assembler.prelude == sealed


@pytest.mark.asyncio
async def test_a_new_curiosity_does_reseal_and_carries_its_diff(store):
    now = time.time()
    concerns(store, ("po-a", A_OLD, 1.0, now - 3600))
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    _clocked(brain)

    curiosity.add(store, "Why is the hallway light on at noon?", now=now)
    result = await brain.mind_reseal.tick()
    assert result and result["ran"] and result["ok"], result
    assert "hallway light" in brain.assembler.prelude
    assert result["diff"] == ["@@ -3,0 +4,2 @@", "+Questions I am holding:",
                              "+- Why is the hallway light on at noon?"], result["diff"]
    health = brain.health()["prelude"]["on_my_mind"]
    assert health["reseals"] == 1
    assert health["last_diff"] == result["diff"]
    assert health["last_diff_at"] and health["last_diff_at"].endswith("Z")


@pytest.mark.asyncio
async def test_each_reseal_logs_one_info_line_with_the_diff(store, caplog):
    now = time.time()
    brain = sealed_brain(store)
    converse(store, brain, run="r1")
    _clocked(brain)

    curiosity.add(store, "Who left the umbrella by the door?", now=now)
    with caplog.at_level(logging.INFO, logger="brain.app"):
        result = await brain.mind_reseal.tick()
    assert result and result["ran"], result
    lines = [r for r in caplog.records if r.getMessage().startswith("on my mind: re-seal diff")]
    assert len(lines) == 1, [r.getMessage() for r in caplog.records]
    assert lines[0].levelno == logging.INFO
    message = lines[0].getMessage()
    assert "\n" not in message
    carried = json.loads(message.split(": ", 2)[2])
    assert "+- Who left the umbrella by the door?" in carried


def test_the_diff_is_bounded_to_twenty_lines():
    before = "\n".join(f"- old {i}" for i in range(40))
    after = "\n".join(f"- new {i}" for i in range(40))
    lines = on_my_mind_diff(before, after)
    assert len(lines) == ON_MY_MIND_DIFF_LINES == 20
    assert lines[-1].startswith("... ") and "more line(s)" in lines[-1]
    assert not any(line.startswith(("---", "+++")) for line in lines)
    assert on_my_mind_diff("same", "same") == []


def test_the_sealed_wording_names_only_what_the_seal_carries(store):
    now = time.time()
    concerns(store, ("po-a", A_OLD, 1.0, now - 3600))
    curiosity.add(store, "Why does Ryan keep the blinds half closed?", now=now - 400)
    prelude = prelude_for_store(store, None, now=_at(now))
    wording = dict(prelude.on_my_mind_wording)
    assert wording.get("po-a") == A_OLD
    assert "Why does Ryan keep the blinds half closed?" in wording.values()
    assert on_my_mind_rows(store) is not None
