"""BRIEF 695b: his talking to it ends the quiet after an unmute.

Ryan: "minor tweak, if I talk to the robot the unmute fade should be removed
totally. If I decide to talk to it, that refutes the assumption that I
don't." 695 made the post-unmute damper a pressure halving every 120 s from
`state.mute.updated_at`. Now it is 0 from his first turn TO THE ROBOT later
than that row -- a turn of his by the gate's own reader of one
(`inner_life.since_his_turn_s`: role user, `source IN HIS_TURN_SOURCES`, the
his-turn damper's source) -- and stays 0 until the next mute ends. A line
it overheard (`source='overheard'`) and a turn the addressing gate refused
(a `turn_dropped` ledger row and no `turns` row) are not his turns to it,
and the quiet fades as 695 has it. The his-turn damper stands.

Every instant is derived from a row this file seeds; every store is a real
`Store` under tmp_path.
"""

from __future__ import annotations

import datetime as dt

import pytest
from brain.body.mute import SOURCE_CONSOLE, MuteSwitch
from brain.row_keys import TURN_ROLE_HIS
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from mind.common import epoch
from mind.interests import live_session

from .test_453_the_gates_two_dead_parts import _Clocks, build

HL = moment_mod.POST_UNMUTE_HL_S
FULL = moment_mod.POST_UNMUTE_DAMPER


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-695b.db") as handle:
        yield handle


def _switch(store) -> MuteSwitch:
    return MuteSwitch(store, broadcast=lambda frame, session=None: 0,
                      writer="brain.console")


def _unmute(store) -> float:
    """A mute and its end through the real switch; the unmute's own stamp."""
    switch = _switch(store)
    switch.set(True, source=SOURCE_CONSOLE)
    switch.set(False, source=SOURCE_CONSOLE)
    row = store.get("state", "mute")
    at = epoch((row or {}).get("updated_at"))
    assert at is not None and row["json"] is False
    return float(at)


def _iso(at: float) -> str:
    """The store's own `turns.ts` shape (`...T..:..:..mmmZ`)."""
    return dt.datetime.fromtimestamp(at, dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _turn(store, at: float, *, source: str, session: str | None = None) -> None:
    """One `turns` row through the real writer, its stamp then moved to `at`
    (the store refuses a caller's `ts`, so a turn 10 s after the unmute is
    the writer's row restamped -- `tests/test_quiet_gate.py`'s way)."""
    row_id = store.append("turns", {"session_id": session or live_session(),
                                    "role": TURN_ROLE_HIS,
                                    "text": "hello robot", "source": source,
                                    "speaker": "Ryan"}, writer="test")
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?", (_iso(at), row_id))
    store._conn.commit()


def _refused(store, at: float) -> None:
    """A turn the addressing gate refused as not addressed, as the engine
    leaves it (`RunEngine._turn_dropped`): a `turn_dropped` ledger row and
    NO `turns` row (only an `overheard`/`no_who` drop stores the words, as
    `overheard`)."""
    from brain.turn import rows as turn_rows
    from brain.turn import why

    why.write_row(store, turn_rows.build_turn_dropped_row(
        session_id="reachy", reason=f"addressing:{rows.ADDRESSING_WHY_CLOSED}",
        phase_idle=True, text="hello robot", trigger="voice"), writer="test")
    del at  # the drop's instant is the row's own; nothing reads it as his turn


def _post_at(store, wall: float) -> tuple[float, str]:
    """The post-unmute share alone, at `wall`, through the task's own mute
    reading and the gate's own `_dampers` (his-turn damper off)."""
    clocks = _Clocks(wall)
    _m, gate, task = build(store, clocks)
    muted, unmuted_at = task._mute_reading()
    assert muted is False and unmuted_at is not None
    return gate._dampers(now=clocks.clock(), muted=False, unmuted_at=unmuted_at,
                         speaking=False, his_turn=False)


def _faded(age: float) -> float:
    return FULL * 2 ** (-age / HL)


def test_his_turn_at_10_s_ends_it_at_once_and_it_stays_ended(store):
    u = _unmute(store)
    before, why = _post_at(store, u + 5.0)
    assert before == pytest.approx(_faded(5.0), abs=1e-3) and why == "post_unmute"
    _turn(store, u + 10.0, source="voice")
    assert _post_at(store, u + 10.0) == (0.0, ""), "not 0 the instant he spoke"
    assert _post_at(store, u + 300.0) == (0.0, ""), "back after he spoke"


def test_a_web_turn_ends_it_too(store):
    u = _unmute(store)
    _turn(store, u + 10.0, source="web")
    assert _post_at(store, u + 60.0) == (0.0, "")


@pytest.mark.parametrize("session", ["reachy-iv", "bench-695b"])
def test_a_turn_in_another_session_does_not_end_it(store, session):
    """Only his turns in the LIVE session (`interests.live_session()`, the
    gate's own): an interview or bench session's voice turn is not his turn
    to the robot, and the quiet fades as 695."""
    assert session != live_session()
    u = _unmute(store)
    _turn(store, u + 10.0, source="voice", session=session)
    post, why = _post_at(store, u + 300.0)
    assert post == pytest.approx(_faded(300.0), abs=1e-3) and why == "post_unmute"
    _turn(store, u + 20.0, source="voice")
    assert _post_at(store, u + 300.0) == (0.0, ""), "a live-session turn ends it"


@pytest.mark.parametrize("session", ["reachy-iv", "bench-695b"])
def test_the_his_turn_damper_shares_the_live_session_read(store, session):
    """The his-turn damper is the same memoised read, so the filter reaches
    it: a bench or interview turn is not his turn, a live one still is."""
    clocks = _Clocks(0.0)
    _turn(store, 0.0, source="voice", session=session)
    clocks.wall0 = epoch(str(store._conn.execute(
        "SELECT ts FROM turns ORDER BY id DESC LIMIT 1").fetchone()[0]))
    _m, gate, _task = build(store, clocks)
    assert gate._his_turn_damper(clocks.clock()) == 0.0
    _turn(store, clocks.wall0, source="voice")
    clocks.mono += 1.0
    assert gate._his_turn_damper(clocks.clock()) == pytest.approx(
        moment_mod.W_HIS_TURN * (1.0 - 1.0 / moment_mod.HIS_TURN_FADE_S), abs=1e-3)


def test_the_console_ignores_another_sessions_turn(store):
    from brain.console import social_views

    u = _unmute(store)
    _turn(store, u + 10.0, source="voice", session="reachy-iv")
    got = social_views.speaking_up(store, now=u + 300.0)["unmute_damper"]
    assert got["cleared_by_his_turn"] is False
    assert got["now"] == pytest.approx(_faded(300.0), abs=1e-3)


def test_his_turn_before_the_unmute_ends_nothing(store):
    u = _unmute(store)
    _turn(store, u - 30.0, source="voice")
    post, why = _post_at(store, u + 120.0)
    assert post == pytest.approx(_faded(120.0), abs=1e-3) and why == "post_unmute"


@pytest.mark.parametrize("source", ["overheard", "social"])
def test_a_line_it_overheard_or_its_own_fades_as_695(store, source):
    u = _unmute(store)
    _turn(store, u + 10.0, source=source)
    post, why = _post_at(store, u + 300.0)
    assert post == pytest.approx(_faded(300.0), abs=1e-3) and why == "post_unmute"


def test_a_turn_refused_as_not_addressed_fades_as_695(store):
    u = _unmute(store)
    _refused(store, u + 10.0)
    post, why = _post_at(store, u + 300.0)
    assert post == pytest.approx(_faded(300.0), abs=1e-3) and why == "post_unmute"


def test_a_second_mute_and_unmute_starts_it_again(store):
    u1 = _unmute(store)
    _turn(store, u1 + 10.0, source="voice")
    assert _post_at(store, u1 + 60.0) == (0.0, "")
    _unmute(store)
    #: The second unmute at u1 + 100 (the real writer's row, its stamp moved
    #: off the first's millisecond): his turn at u1 + 10 is before it.
    u2 = u1 + 100.0
    store._conn.execute("UPDATE state SET updated_at = ? WHERE key = 'mute'", (_iso(u2),))
    store._conn.commit()
    post, why = _post_at(store, u2 + 120.0)
    assert post == pytest.approx(_faded(120.0), abs=1e-3) and why == "post_unmute"
    _turn(store, u2 + 130.0, source="voice")
    assert _post_at(store, u2 + 140.0) == (0.0, "")


def test_the_his_turn_damper_stands(store):
    """Cleared is the unmute's share only: his turn's own damper is still
    the full `W_HIS_TURN` the instant he speaks, and is the blame."""
    u = _unmute(store)
    _turn(store, u + 10.0, source="voice")
    clocks = _Clocks(u + 10.0)
    _m, gate, task = build(store, clocks)
    _muted, unmuted_at = task._mute_reading()
    total, why = gate._dampers(now=clocks.clock(), muted=False, unmuted_at=unmuted_at,
                               speaking=False)
    assert total == pytest.approx(moment_mod.W_HIS_TURN) and why == "his_turn"


def test_one_read_of_his_turn_serves_both_dampers(store, monkeypatch):
    """No new store read on the loop: the unmute's clearing is the his-turn
    damper's own memoised read."""
    from brain.mind_loop import inner_life as il_mod

    u = _unmute(store)
    _turn(store, u + 10.0, source="voice")
    reads = [0]
    real = il_mod.since_his_turn_s

    def counting(*a, **kw):
        reads[0] += 1
        return real(*a, **kw)

    monkeypatch.setattr(il_mod, "since_his_turn_s", counting)
    clocks = _Clocks(u + 20.0)
    _m, gate, task = build(store, clocks)
    _muted, unmuted_at = task._mute_reading()
    for _ in range(3):
        gate._dampers(now=clocks.clock(), muted=False, unmuted_at=unmuted_at,
                      speaking=False)
    assert reads[0] == 1


def test_the_console_says_his_turn_cleared_it(store):
    from brain.console import social_views

    u = _unmute(store)
    before = social_views.speaking_up(store, now=u + 5.0)["unmute_damper"]
    assert before["cleared_by_his_turn"] is False and before["now"] > 9.0
    _turn(store, u + 10.0, source="voice")
    got = social_views.speaking_up(store, now=u + 300.0)["unmute_damper"]
    assert got["cleared_by_his_turn"] is True and got["now"] == 0.0
    assert got["since_unmute_s"] == pytest.approx(300.0, abs=0.2)
    _switch(store).set(True, source=SOURCE_CONSOLE)
    muted = social_views.speaking_up(store, now=u + 300.0)["unmute_damper"]
    assert muted["muted"] is True and muted["now"] == FULL
    assert muted["cleared_by_his_turn"] is False


def test_the_console_overheard_line_does_not_clear_it(store):
    from brain.console import social_views

    u = _unmute(store)
    _turn(store, u + 10.0, source="overheard")
    got = social_views.speaking_up(store, now=u + 300.0)["unmute_damper"]
    assert got["cleared_by_his_turn"] is False
    assert got["now"] == pytest.approx(_faded(300.0), abs=1e-3)
