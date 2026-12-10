"""BRIEF 351: a refused play is no activity. `personality.md` 4.4.

**THE DEFECT, NAMED BY 344'S AGENT.** When `roon_play_music` refused the
deliberation's pick -- an artist the library does not hold, a core that did
not answer -- `start` still wrote MUSIC in force with `played: false`. The zone
was then quiet on the next two ticks past the settle, 343 read that quiet as
HIS HAND, and music was held off for the evening on a play that never began:
a false reading of Ryan, made by the faculty that exists to honour him.

**THREE STATES WHERE THERE ARE THREE.** A start that PLAYED; a start that was
REFUSED; and NO start (a decline, the refractory, an unreachable model). The
state row, the ledger row, the tick's word and `/health` keep them apart: a
refusal is never `started`, never `nothing`, and never his hand.

**THE PLAY IS REFUSED BY THE REAL EXECUTOR.** `RealTools` is 343's: the REAL
`roon_play_music` over the REAL `RoonAdapter.play_music` over a scripted core
whose surface is the installed `RoonApi`'s. The two refusal kinds the brief
names are scripted at the core, never as a hand-written answer: a library
without the artist (the core's `No Results` heading -> `no_results`) and a
core whose browse never answers (`roonapi` returning None -> `timeout`). The
model is reached through `relief_bench` -- the real gateway over a mock
transport. Nothing reaches a core, a zone, the live Tier B or the Pi.

**NO DATE LITERAL.** Every instant is 344's `in_window`: the day off a row the
store stamped, the hour off his rule's own `MUSIC_FROM_H`.

**EVERY ARM WAS SEEN TO FAIL** on the pre-351 `activities.py` (origin/main
`8db9a8d79`) with this file and 343's library-holding core in place.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.integrations import roon
from brain.mind_loop import activities as act
from brain.store import Store
from mind.common import read_state, write_state

from mind import mood, relief
from tests.rules import relief_bench
from tests.rules.test_343_music_he_stopped_stays_stopped import ScriptedCore
from tests.rules.test_344_music_is_reached_for_not_executed import (
    TICK_S,
    build,
    in_window,
    rows,
    seed,
    tick,
)
from tests.rules.test_344_music_is_reached_for_not_executed import (
    roon as roon_calls,
)

#: An artist the scripted library does not hold, named by the robot itself.
MISSING = "The Sundays"

#: The two refusal kinds the brief names, each scripted AT THE CORE, with the
#: slug the real executor answers for it.
KINDS = {
    "the library lacks the pick": (dict(library=frozenset()), roon.REASON_NO_RESULTS),
    "the core did not answer": (dict(browse_answers=False), roon.REASON_TIMEOUT),
}


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 never has a brain store."""
    with Store.open(tmp_path / "bench-351.db") as handle:
        yield handle


def seed_mood(store: Any, now: float) -> float:
    """A mood row whose engagement anchor is three hours before `now`, so the
    discharge -- which moves it -- is visible. Returns the anchor.

    BRIEF 919: the discharge is a share of the level the need has, never a
    reset to `now`, so the anchor must sit past `drives.RESTLESS_AFTER_MIN`
    (75 min) for there to be a level to ease; an hour reads 0.0 and a share
    of nothing leaves the anchor where it is."""
    anchor = now - 3 * 3600.0
    write_state(store, mood.STATE, {"last_engaged_at": anchor, "updated_at": anchor},
                writer="test.351")
    return anchor


async def refused(store: Any, kind: str, *replies: dict[str, Any]):
    """Ask, then act on a music pick the scripted core refuses. The zone reads
    `stopped` throughout, because nothing ever played in it."""
    core_kw, slug = KINDS[kind]
    now = in_window(store)
    seed(store, now)
    anchor = seed_mood(store, now)
    core = ScriptedCore(state="stopped", **core_kw)
    task, tools, sent = build(
        store, now, relief_bench.music(MISSING, why="something bright"), *replies,
        core=core)
    assert (await tick(task, store, now))["status"] == "deliberating"
    out = await tick(task, store, now + TICK_S)
    return task, tools, sent, core, now, anchor, slug, out


# ------------------------------------------ 1. nothing in force, and no hold


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", sorted(KINDS))
async def test_A_REFUSED_PLAY_LEAVES_NOTHING_IN_FORCE_AND_NO_HOLD_AFTER_QUIET_TICKS(
        store, kind):
    """Build steps (1) and (2). MUTATION (the pre-351 code): MUSIC in force with
    `played: false`, and the quiet zone past the settle is read as his hand --
    a `stopped by hand` row and a hold to the end of his window."""
    task, tools, _sent, _core, now, _anchor, _slug, out = await refused(store, kind)
    assert out["status"] == "refused" and out["activity"] is None, out

    row = read_state(store, act.STATE) or {}
    assert row["activity"] is None and row["music"] is None
    assert row["reason"] == act.REASON_PLAY_REFUSED

    #: Well past the settle, on more than HAND_TICKS ticks, the zone still
    #: reads `stopped` -- and nothing reads it as his hand.
    start = now + TICK_S
    for step in range(1, act.HAND_TICKS + 3):
        await tick(task, store, start + act.MUSIC_SETTLE_S + step * TICK_S)
    assert [s for s in rows(store, act.EVENT_STOP)
            if s.get("reason") == act.REASON_HIS_HAND] == []
    after = read_state(store, act.STATE) or {}
    assert not after.get("music_held_until") and not after.get("music_hand_at")
    assert task.health()["music_hold"] is None
    assert (await task.readings(task.now())).music_held_until == 0.0
    assert "roon_transport" not in roon_calls(tools), "a stop for a play that never began"


# --------------------------------------- 2. the row carries the pick and why


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", sorted(KINDS))
async def test_THE_STATE_ROW_CARRIES_THE_PICK_AND_THE_REASON_AND_NOTHING_IS_DISCHARGED(
        store, kind):
    """Build steps (1) and (4). MUTATION (the pre-351 code): no `play_refused`
    on the row, an `activity.start` ledger row for a play that never sounded,
    the engagement anchor moved by a discharge for nothing done, the zone left
    at the robot's 8, and no `/health` count."""
    task, tools, _sent, core, now, anchor, slug, out = await refused(store, kind)
    when = now + TICK_S

    row = read_state(store, act.STATE) or {}
    refusal = row["play_refused"]
    assert refusal["pick"]["query"] == MISSING and refusal["pick"]["type"] == "artist"
    assert refusal["pick"]["from"] == relief.FROM_ITS_OWN
    assert refusal["reason"] == slug and refusal["error"]
    assert out["pick"]["query"] == MISSING and out["why"] == slug

    #: The ledger says REFUSED, never START.
    assert [r for r in rows(store, act.EVENT_START) if r["activity"] == act.MUSIC] == []
    (logged,) = rows(store, act.EVENT_PLAY_REFUSED)
    assert logged["chose"] == act.MUSIC and logged["activity"] is None
    assert logged["refusal"]["reason"] == slug
    assert logged["discharged"] is False and out["discharged"] is False
    assert logged["relief"]["choice"] == act.MUSIC

    #: Nothing was done, so nothing was discharged and nothing damped.
    assert (read_state(store, mood.STATE) or {})["last_engaged_at"] == anchor
    assert act.MUSIC not in (row.get("last") or {})

    #: The level the robot set is put back where the zone had it.
    assert core.level == 42 and refusal["volume_restored"] is True
    assert tools.named("roon_volume")[-1]["percent"] == 42

    block = task.health()["relief"]
    assert block["play_refused"] == 1
    assert block["chose_music"] == 1, "the deliberation DID choose music"
    assert block["refused"] == 0, "a refused play is not an unanswered deliberation"
    assert task.health()["reason"] == act.REASON_PLAY_REFUSED
    assert when == row["since_ts"]


# ----------------------------- 3. the refractory holds; it falls to not-music


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", sorted(KINDS))
async def test_A_SECOND_TICK_INSIDE_THE_REFRACTORY_ASKS_NOTHING_AND_FALLS_TO_NOT_MUSIC(
        store, kind, monkeypatch):
    """Build step (3). MUTATION (the pre-351 code): the next tick finds MUSIC
    in force and keeps it, so the robot "listens" to silence instead of
    falling through. And no other path re-enters music: across the whole
    refractory there is one play and one ask. BRIEF 484 (9): at a plain want
    (the restless lift held at 1 here), the half-life is the old 600 s."""
    from brain.mind_loop import activities as act_mod

    monkeypatch.setattr(act_mod, "relief_want", lambda _r: 1.0)
    task, tools, sent, _core, now, _anchor, _slug, _out = await refused(
        store, kind, relief_bench.music(MISSING))
    nxt = await tick(task, store, now + 2 * TICK_S)
    assert nxt["status"] == "started" and nxt["activity"] not in (None, act.MUSIC), nxt
    assert nxt["relief"]["declined"] is not None
    assert len(sent) == 1, "asked again inside the refractory"

    asked_at = now
    for when in (now + 3 * TICK_S, asked_at + relief.REFRACTORY_S - 1.0):
        out = await tick(task, store, when)
        assert out.get("activity") != act.MUSIC, out
    assert len(sent) == 1
    assert len(tools.named("roon_play_music")) == 1
    assert (read_state(store, act.STATE) or {})["activity"] != act.MUSIC


# ------------------------------------------------ 4. a played start, unchanged


@pytest.mark.asyncio
async def test_A_PLAYED_START_IS_UNCHANGED_AND_ONLY_IT_STARTS_THE_HAND_READING(store):
    """Build steps (2) and (5). The played path is the pre-351 one: MUSIC in
    force, `played: true`, an `activity.start` row, the discharge, and the
    settle timed from its own `since_ts`. MUTATION (the pre-351 code): a row
    in force whose play did NOT sound (`played: false`, as every pre-351
    refusal wrote) also fed `music_started_at`, which is what turned the quiet
    after it into his hand."""
    now = in_window(store)
    seed(store, now)
    anchor = seed_mood(store, now)
    task, tools, _sent = build(store, now, relief_bench.music("Neil Young"))
    await tick(task, store, now)
    out = await tick(task, store, now + TICK_S)
    assert out["status"] == "started" and out["activity"] == act.MUSIC
    assert out["music"]["played"] is True and out["discharged"] is True
    assert roon_calls(tools) == ["roon_now_playing", "roon_volume", "roon_play_music"]
    row = read_state(store, act.STATE) or {}
    assert row["activity"] == act.MUSIC and "play_refused" not in row
    assert len(rows(store, act.EVENT_START)) == 1
    assert (read_state(store, mood.STATE) or {})["last_engaged_at"] != anchor
    r = await task.readings(now + 2 * TICK_S)
    assert r.music_started_at == row["since_ts"]

    #: The same row as a pre-351 refusal wrote it: in force, never played.
    write_state(store, act.STATE, {**row, "music": {**row["music"], "played": False}},
                writer="test.351")
    assert (await task.readings(now + 2 * TICK_S)).music_started_at == 0.0

    #: And the played start wrote no refusal anywhere.
    assert rows(store, act.EVENT_PLAY_REFUSED) == []
    assert task.health()["relief"]["play_refused"] == 0


@pytest.mark.asyncio
async def test_AN_UNCONFIRMED_PLAY_STAYS_IN_FORCE_BUT_IS_NEVER_READ_AS_HIS_HAND(store):
    """`play_unconfirmed` is the one refusal that does not promise nothing
    played: an action was fired and the core did not answer it. So it is not
    `refused` (music that may be sounding must stay stoppable by a
    conversation), `played` is None, and the quiet after it is not his hand.
    MUTATION (the pre-351 code): `played: false`, and two quiet ticks past
    the settle write a hold."""
    now = in_window(store)
    seed(store, now)
    core = ScriptedCore(state="stopped", action_answers=False)
    task, tools, _sent = build(store, now, relief_bench.music("Neil Young"), core=core)
    await tick(task, store, now)
    out = await tick(task, store, now + TICK_S)
    assert out["status"] == "started" and out["activity"] == act.MUSIC
    assert out["music"]["played"] is None
    assert out["music"]["why"] == roon.REASON_PLAY_UNCONFIRMED
    for step in range(1, act.HAND_TICKS + 3):
        await tick(task, store, now + TICK_S + act.MUSIC_SETTLE_S + step * TICK_S)
    assert [s for s in rows(store, act.EVENT_STOP)
            if s.get("reason") == act.REASON_HIS_HAND] == []
    assert task.health()["music_hold"] is None
