"""BRIEF 929: music the robot starts for itself plays at 10, never above.

Ryan, 12-10: "make sure that it plays with a volume of 10 when it does, never
higher"; earlier: "Default volume at 10, I can turn it up if I want to".

* its own start sets the zone to 8 (Ryan's amendment), or leaves a level at
  or below 8 where it is;
* any `roon_volume` call of its own initiative is refused above 10 at the Roon
  tool's boundary (`roon.his_turn` reads the provenance the engine already
  stamps on `ToolContext`), and the registry's `tool_calls` row says so;
* the one exemption (planning's ruling): the level its start found, given
  back once after its music has stopped, checked against the start's own
  record (`roon.LEVEL_FOUND_STATE`) and the core's state, with its own row;
* his own turn's number is his and is not held;
* when music is left out of the choice, the tick's row and
  `/health.mind.activities` say which clause of his rule held.

The Roon side is the REAL executors over 343's scripted core, so the level a
test reads is the one the library was asked to set.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from brain.integrations import roon
from brain.mind_loop import activities as act
from brain.store import Store
from brain.tools.registry import ToolContext, ToolRegistry
from mind.common import read_state

from brain import row_keys as rk
from tests.rules.test_343_music_he_stopped_stays_stopped import (
    RealTools,
    ScriptedCore,
    at_local,
    build,
    run_tick,
    seed_last_played,
    seed_restless,
    seed_room,
    start_music,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def volume_call(store: Any, core: ScriptedCore, percent: int,
                **ctx_kw: Any) -> tuple[Any, list[dict[str, Any]]]:
    """One `roon_volume` through the REAL registry, which writes the row."""
    tools = RealTools(core)
    reg = ToolRegistry(list(tools.tools.values()))

    async def go() -> Any:
        return await reg.execute(
            "roon_volume",
            json.dumps({"zone": act.MUSIC_ZONE, "percent": percent}),
            ToolContext(store=store, session_id="reachy",
                        tool_name="roon_volume", **ctx_kw))

    result = asyncio.run(go())
    rows = store.query("ledger", where={"source": rk.TOOL_CALL_SOURCE},
                       order="id asc", limit=20)
    return result, [r["json"] for r in rows if isinstance(r.get("json"), dict)
                    and r["json"].get("event") == rk.TOOL_CALL_EVENT]


# ------------------------------------------------- 1. its own play sets 8


def test_its_own_play_sets_eight_under_the_ceiling_of_ten():
    """MUTATION: a play level above the tool's own ceiling."""
    assert act.MUSIC_VOLUME == 8
    assert roon.OWN_VOLUME_CAP == 10


def restore_rows(store: Any) -> list[dict[str, Any]]:
    rows = store.query("ledger", where={"source": roon.STORM_SOURCE},
                       order="id asc", limit=50)
    return [r["json"] for r in rows if isinstance(r.get("json"), dict)
            and r["json"].get("event") == roon.RESTORE_EVENT]


def own_volume(tools: RealTools, store: Any, percent: int) -> dict[str, Any]:
    """An own-initiative call (no turn of his) with the production context."""
    return asyncio.run(tools.tools["roon_volume"].executor(
        {"zone": act.MUSIC_ZONE, "percent": percent},
        ToolContext(store=store, tool_name="roon_volume")))


def test_at_42_it_plays_at_8_and_after_it_stops_the_zone_reads_42(store):
    """MUTATION: no restore exemption at the boundary (the 42 is refused)."""
    core = ScriptedCore(volume=42)
    task, tools, _ = start_music(store, core)
    assert tools.named("roon_volume")[0]["percent"] == 8
    assert core.level == 8
    row = read_state(store, act.STATE) or {}
    assert row["music"]["volume"] == 8 and row["music"]["volume_before"] == 42
    core.state = "paused"
    out = asyncio.run(task._stop_music(row["music"], transport=False))
    assert core.level == 42, out
    assert out["volume_restored"] is True
    (logged,) = restore_rows(store)
    assert (logged["from"], logged["to"]) == (8, 42)
    #: ONCE: the record is spent, so a second own 42 is held to the ceiling.
    again = own_volume(tools, store, 42)
    assert again["reason"] == roon.REASON_OWN_OVER_CAP


def test_a_restore_while_its_track_still_plays_is_refused(store):
    """MUTATION: drop the playing-state check from `_own_restore`."""
    core = ScriptedCore(volume=42)
    task, tools, _ = start_music(store, core)
    assert core.state == "playing"
    answer = own_volume(tools, store, 42)
    assert answer["reason"] == roon.REASON_RESTORE_PLAYING
    assert core.level == 8 and restore_rows(store) == []


def test_a_restore_above_the_level_found_is_refused(store):
    """MUTATION: drop the `found` bound from `_own_restore`."""
    core = ScriptedCore(volume=42)
    task, tools, _ = start_music(store, core)
    core.state = "stopped"
    answer = own_volume(tools, store, 50)
    assert answer["reason"] == roon.REASON_RESTORE_ABOVE
    assert core.level == 8 and restore_rows(store) == []


# --------------------------- 2. its own call of 25 is refused, with its row


def test_its_own_volume_call_of_25_is_refused_and_writes_its_row(store):
    """MUTATION: drop the own-initiative clause in `roon_volume`. No turn of
    his names this call (the activities seam's context), so it is the robot's."""
    core = ScriptedCore(volume=6)
    result, rows = volume_call(store, core, 25, read_only=False)
    assert result.result["reason"] == roon.REASON_OWN_OVER_CAP
    assert core.level == 6, "the zone was never touched"
    (row,) = rows
    assert row[rk.TOOL_CALL_NAME] == "roon_volume"
    assert row[rk.TOOL_CALL_REASON] == roon.REASON_OWN_OVER_CAP
    assert roon.REASON_OWN_OVER_CAP in roon.REFUSAL_REASONS


def test_an_inner_life_pass_is_its_own_initiative_too(store):
    """A pass rides a voice-shaped source but is the robot's own."""
    core = ScriptedCore(volume=6)
    result, _ = volume_call(store, core, 25, turn_source="voice",
                            pass_kind="quiet_pressure")
    assert result.result["reason"] == roon.REASON_OWN_OVER_CAP
    assert core.level == 6


# ----------------------------------------- 3. his spoken 30 goes through


def test_his_spoken_volume_30_goes_through(store):
    """MUTATION: hold every call to 10, his included."""
    core = ScriptedCore(volume=10)
    result, rows = volume_call(store, core, 30, turn_source="voice")
    assert result.result.get("ok") is True, result.result
    assert core.level == 30
    assert rows[0][rk.TOOL_CALL_OK] is True


# --------------------------------- 4. a zone already at 6 is left at 6


def test_its_own_play_with_the_zone_at_6_leaves_6(store):
    """MUTATION: set 10 unconditionally -- that would RAISE his quiet room."""
    core = ScriptedCore(volume=6)
    task, tools, _ = start_music(store, core)
    assert tools.named("roon_volume") == []
    assert core.level == 6
    row = read_state(store, act.STATE) or {}
    assert row["music"]["volume"] == 6
    assert row["music"]["volume_set"] is False


# ------------------- 5. which clause held, on the row and /health.mind


def test_the_clause_that_left_music_out_is_on_the_row_and_health(store):
    """MUTATION: keep the clause off the row or off `/health`.

    Outside his hours, somebody present: the tick starts something that is
    not music, and "why did it not play" is readable on both surfaces."""
    now = at_local(act.MUSIC_FROM_H - 3.0)
    seed_last_played(store, now)
    seed_restless(store, now, level=0.0)
    seed_room(store, now)
    task = build(store, now, tools=RealTools())
    out = run_tick(task)
    assert out["status"] in ("started", "nothing", "kept"), out
    row = read_state(store, act.STATE) or {}
    closed = row["music_closed"]
    assert closed["clause"] == "the hour"
    assert closed["why"] == act.music_refusal(act.Readings(
        music_enabled=True, music_zone=act.MUSIC_ZONE,
        local_hour=act.MUSIC_FROM_H - 3.0, present=True, people=1))
    block = task.health()
    assert block["music_closed"]["clause"] == "the hour"
    assert block["music_closed"]["why"] == closed["why"]
