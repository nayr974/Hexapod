"""BRIEF O2 (rider, planning 12-07): which views rode into each turn.

`views_rode` on the run's ONE `late_context` ledger row: the page ids whose
"What I think:" line was in the reply's prompt, by both of 866's routes (the
turn's page section, the warm PAGE item in the late tail). No new row, no
prompt text stored.
"""

from __future__ import annotations

import pytest
from brain.context import blocks
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import late_context as lc

from mind import position as P
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    Gateway,
    assembler,
    engine_for,
    his_turn,
)
from tests.rules.test_866_a_tested_view_rides_with_its_page import (
    BRIEF,
    GAME_BRIEF,
    ON_PUMPS,
    ON_WEATHER,
    held,
    page_row,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "views-o2.db") as handle:
        yield handle


def _late_rows(store) -> list[dict]:
    rows = store.query("ledger", where={"source": lc.LEDGER_SOURCE}, order="id asc",
                       limit=50)
    return [r["json"] for r in rows if isinstance(r.get("json"), dict)
            and r["json"].get("event") == lc.LEDGER_EVENT]


async def _turn(store, words: str, *pages_: dict) -> dict:
    asm = assembler(store)
    asm.pages_on_turn = blocks.pages_on_turn(list(pages_))
    engine, _sink = engine_for(store, Gateway([[TextDelta(text="Hm.")]]), [],
                               assembler=asm)
    await his_turn(engine, words)
    rows = _late_rows(store)
    assert len(rows) == 1, rows
    return rows[0]


@pytest.mark.asyncio
async def test_a_turn_with_a_riding_view_writes_its_page_id(store) -> None:
    row = await _turn(store, ON_PUMPS, page_row("heat-pumps", "Heat pumps", held()))
    assert row["views_rode"] == ["heat-pumps"]


@pytest.mark.asyncio
async def test_a_turn_with_no_view_writes_an_empty_list(store) -> None:
    row = await _turn(store, ON_WEATHER, page_row("heat-pumps", "Heat pumps", held()))
    assert row["views_rode"] == []
    assert P.RIDE_PREFIX not in str(row)


def test_two_views_from_two_pages_by_the_two_routes_write_both(store) -> None:
    pumps = page_row("heat-pumps", "Heat pumps", held())
    game = page_row("twilight-imperium", "Twilight Imperium", held(brief=GAME_BRIEF))
    asm = assembler(store)
    asm.pages_on_turn = blocks.pages_on_turn([pumps])
    #: The game page reaches the prompt only by the warm route (its view
    #: line as `WarmMemory` hands it), never by the page section.
    warm_view = P.ride_line(game)
    late = lc.LateContext._memory_text(
        lc._RunLate(run_id="", session_id="", heard=""), "game",
        {"ok": True, "memories": ["Twilight Imperium: a long board game", warm_view]})
    ctx = asm.build(ON_PUMPS, session_id="reachy", now=1.0e9, late=late)
    assert P.ride_line(pumps) == f"{P.RIDE_PREFIX}{BRIEF}"
    assert sorted(ctx.views_rode) == ["heat-pumps", "twilight-imperium"]
