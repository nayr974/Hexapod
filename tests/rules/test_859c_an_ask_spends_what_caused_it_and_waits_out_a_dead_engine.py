"""BRIEF 859c: an asked item's pass spends what caused it, and nothing of the
inner life runs against a dead engine.

personality.md 4 and 6. Three defects of 12-06 22:51Z-22:56Z on t55029:

(a) 32 passes in 95 s while Tier A was down (`engine.down`, ledger 8946918,
    22:54:52Z), each writing an identical 1,860-char `inner_life` observation
    and an empty reply row. Now the one gate where passes are launched
    (`inner_life.engine_spell`, read off the gateway's 842 spell, not a timer)
    starts nothing while the spell holds; the first launch after `engine.up`
    runs.
(b) The same ask run at 22:51:45Z, 22:53:40Z and 22:54:49Z. THE CAUSE, read in
    the code against the rows: two open asks (t55029 and t55084, the same
    subject) each held a want; t55084's (about 13, past the mull's floor of 11
    on its own) raised every mull, but the mull worked the FIRST-NAMED ask
    (`_asked_wanted`), t55029, and spent only t55029's want. The want that
    raised the next mull was never spent. (The slip was not it: each of the
    three wrote REFLECT lines and was no slip by 859b's rule.) Now the mull
    works the ask whose want is highest; and a pass, kept note or slip alike,
    spends its ask's want, and a slip's own opening is shown to the next pass.
(c) An empty or errored reply writes no turn pair and is no pass.

THE REPLAY FIXTURE is `tests/fixtures/859c_window_1206.json`: the window's
ledger rows the launcher needs, read mode=ro from gx10-1. No engine is
reached: the Tier A drive is a double.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from brain.gateway import TextDelta, TierUnavailable
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import epoch, write_state

from mind import asked
from tests.rules.live_state import no_live_state_dir  # noqa: F401

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "859c_window_1206.json"
SESSION = "reachy"
#: The mull's floor (the 12-06 `social.initiate` rows' `mull.floor`).
MULL_FLOOR = 11.0
DOWN = "tier a is not answering: ConnectError('All connection attempts failed')"
THINKS = ("REFLECT A name he says out loud, short, about what I do here.\n"
          "THOUGHT Perch still holds.")
SLIP = ("I'll check what my record holds about how he names things he loves, "
        "before I decide.")


class Drive:
    """The Tier A drive: the gateway's own down state (842's `engine_down`),
    set by the test as the real one is by a refused connect; a request while
    down is refused as the real one is."""

    def __init__(self, *replies: str, spell_of: Any = None, keeps_spell: bool = True) -> None:
        self.replies = list(replies)
        self.requests: list[Any] = []
        self.spell: int | None = None
        self.spell_of = spell_of
        if keeps_spell:
            self.engine_down = self._engine_down

    def _engine_down(self, tier: str = "a") -> int | None:
        if self.spell_of is not None:
            return self.spell_of(tier)
        return self.spell if tier == "a" else None

    def stream_turn(self, req):
        self.requests.append(req)
        refused = (self._engine_down("a") is not None) if hasattr(self, "engine_down") else False
        reply = self.replies.pop(0) if self.replies else THINKS
        return self._run(reply, refused)

    async def _run(self, reply, refused):
        if refused or isinstance(reply, Exception):
            raise reply if isinstance(reply, Exception) else TierUnavailable(DOWN, tier="a")
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


class Launcher:
    """The mind loop's launch path for one store: the gate prices the mull's
    held wants against its floor (`moment._mull_candidates`: their sum), and a
    mull it affords is `InnerLife.mull` with the wants that raised it."""

    def __init__(self, store: Any, drive: Drive, now: float) -> None:
        self.store = store
        self.drive = drive
        self.t = [float(now)]
        engine = RunEngine(store=store, gateway=drive, broadcast=lambda s, f: None,
                           clock=ManualClock(1000.0), merge_window_s=0.0)
        self.mind = MindLoop(store=store, gateway=None, engine=engine,
                             config=MindConfig(enabled=True, inner_life=True),
                             clock=lambda: self.t[0])
        self.faculty = il.InnerLife(self.mind)

    async def mull(self, now: float, wants: Any) -> dict[str, Any]:
        self.t[0] = float(now)
        return await self.faculty.mull("act", wants=list(wants))

    async def tick(self, now: float, *, extra: float = 0.0) -> dict[str, Any] | None:
        self.t[0] = float(now)
        held = il.held_wants(self.store, now)
        if sum(v for _k, v in held) + extra < MULL_FLOOR:
            return None
        return await self.mull(now, [k for k, v in held if v > 0.0])


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-859c.db") as handle:
        yield handle


def the_ask(store: Any, now: float, *, waited: float = 3600.0) -> dict[str, Any]:
    _, item = asked.ask(store, what="I was wondering if you might think about it.",
                        turn=55029, now=now - waited, by=asked.BY_BACKSTOP)
    return item


def turn_rows(store: Any) -> list[dict[str, Any]]:
    return list(store.query("turns", order="id asc"))


def ledger_events(store: Any, *events: str) -> list[dict[str, Any]]:
    out = []
    for row in store.query("ledger", order="id asc"):
        payload = row.get("json") if isinstance(row.get("json"), dict) else json.loads(
            str(row.get("json") or "{}"))
        if payload.get("event") in events:
            out.append(payload)
    return out


def sent(req: Any) -> str:
    return " ".join(str(m.get("content")) for m in req.messages)


# ======================================================================
# (a) nothing starts in the spell; the first pass comes after engine.up
# ======================================================================


def test_in_the_engine_down_spell_ten_minutes_of_ticks_start_nothing(store):
    t0 = 1_796_597_692.475  # the 12-06 engine.down's own `at`
    item = the_ask(store, t0)
    drive = Drive()
    drive.spell = 2
    launcher = Launcher(store, drive, t0)
    want = f"{asked.WANT_PREFIX}{item['id']}"
    assert dict(il.held_wants(store, t0))[want] > MULL_FLOOR

    async def run() -> list[Any]:
        got = []
        for step in range(0, 601, 10):
            got.append(await launcher.tick(t0 + step))
        return got

    ticks = asyncio.run(run())
    assert drive.requests == [], "no pass starts against a dead engine"
    assert all(t is not None for t in ticks), "the want is unspent: every tick mulls"
    assert turn_rows(store) == [], "no observation row, no empty reply row"
    assert ledger_events(store, "asked.pass", "mind.inner_life",
                         "mind.inner_life.mull") == []
    assert asked.by_key(store, asked.key_of(item))["passes"] == 0
    assert dict(il.held_wants(store, t0 + 600))[want] > MULL_FLOOR, "nothing was spent"

    #: engine.up: the gateway's spell closes (a response from Tier A).
    drive.spell = None
    asyncio.run(launcher.tick(t0 + 610))
    assert len(drive.requests) == 1, "the first launch after engine.up runs"
    rows = turn_rows(store)
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[1]["text"].strip()
    assert asked.by_key(store, asked.key_of(item))["passes"] == 1


def test_the_backstop_waits_out_the_spell(store, monkeypatch):
    drive = Drive()
    drive.spell = 4
    launcher = Launcher(store, drive, 1_796_597_692.475)
    called: list[float] = []
    monkeypatch.setattr("mind.asked.backstop",
                        lambda store, **kw: called.append(kw.get("now")) or {})
    asyncio.run(launcher.mind.tick_residents())
    assert called == [], "the backstop does not start in the spell"
    drive.spell = None
    asyncio.run(launcher.mind.tick_residents())
    assert len(called) == 1


# ======================================================================
# (c) an empty or errored reply writes no turn pair and is no pass
# ======================================================================


@pytest.mark.parametrize("reply", ["", TierUnavailable(DOWN, tier="a")],
                         ids=["empty", "errored"])
def test_an_empty_or_errored_reply_writes_no_rows_and_is_no_pass(store, reply):
    now = 1_796_597_436.418
    item = the_ask(store, now)
    want = f"{asked.WANT_PREFIX}{item['id']}"
    #: A gateway that keeps no down state: the reply itself fails.
    drive = Drive(reply, keeps_spell=False)
    launcher = Launcher(store, drive, now)
    got = asyncio.run(launcher.mull(now, [want]))
    assert len(drive.requests) == 1
    assert turn_rows(store) == [], "no turn pair for an empty or errored reply"
    kept = asked.by_key(store, asked.key_of(item))
    assert kept["passes"] == 0 and not kept.get("slips")
    assert dict(il.held_wants(store, now))[want] > MULL_FLOOR, "nothing was spent"
    assert got.get("discharged") is False
    [row] = ledger_events(store, "mind.inner_life.mull")
    assert row["ran"] is False


# ======================================================================
# (b) a pass spends its ask's want; a slip's opening reaches the next pass
# ======================================================================


def test_two_ticks_after_a_slip_make_one_pass_carrying_the_slips_opening(store):
    t0 = 1_796_597_436.418
    item = the_ask(store, t0)
    drive = Drive(SLIP, THINKS)
    launcher = Launcher(store, drive, t0)

    async def run() -> list[Any]:
        first = await launcher.tick(t0)
        #: two ticks after the slip: one at once, one when the want regrew
        return [first, await launcher.tick(t0 + 60.0), await launcher.tick(t0 + 7200.0)]

    first, soon, later = asyncio.run(run())
    assert first is not None and first.get("spoke_instead") is True
    assert soon is None, "the slip spent the ask's want: no pass a minute later"
    assert later is not None
    assert len(drive.requests) == 2
    prompt = sent(drive.requests[1])
    assert "I'll check what my record holds about how he names things he loves" in prompt
    assert "That checking is this pass" in prompt
    kept = asked.by_key(store, asked.key_of(item))
    assert kept["slips"] == 1 and kept["passes"] == 1
    assert not kept.get("slip_opening"), "a pass that thought clears it"


def test_the_mull_works_the_ask_whose_want_raised_it(store):
    """22:50Z on 12-06: t55029 first-named and worked, t55084's want left to
    raise the next mull."""
    fixture = json.loads(FIXTURE.read_text())
    now = epoch(fixture["occasions"][2]["ts"])
    seed_items(store, fixture["items"])
    #: t55029 just passed on (its live pass at 22:51:47Z); t55084 waited.
    asked.note_pass(store, "asked.t55029", now=now - 76.0)
    drive = Drive()
    launcher = Launcher(store, drive, now)
    asyncio.run(launcher.mull(now, ["asked:t55029", "asked:t55084"]))
    assert "asked.t55084" in sent(drive.requests[0])
    assert asked.by_key(store, "asked.t55084")["passes"] == 2
    assert sum(v for _k, v in il.held_wants(store, now + 120.0)) < MULL_FLOOR


# ======================================================================
# the 22:50Z-22:57Z window replayed through the launcher
# ======================================================================


def seed_items(store: Any, items: Any) -> None:
    rows = []
    for raw in items:
        rows.append({"id": raw["id"], "what": raw["what"], "why": "", "context": "",
                     "subject": raw["subject"], "turns": list(raw["turns"]), "runs": [],
                     "session": SESSION, "by": asked.BY_BACKSTOP,
                     "asked_at": raw["asked_at"], "last_asked_at": raw["asked_at"],
                     "state": asked.OPEN, "standing": asked.STANDING,
                     "passes": raw["passes"], "last_pass_at": raw["last_pass_at"],
                     "notes": [], "sources": [], "came_to": None, "told_at": None,
                     "dropped_at": None, "dropped_why": ""})
    write_state(store, asked.STATE, {asked.ITEMS: rows, asked.CURSOR: 0},
                writer="test-859c")


def asked_sum(store: Any, now: float) -> float:
    return sum(v for k, v in asked.held_wants(store, now))


#: THE NUMBER pressure allows in the window: one pass on each open ask, then
#: nothing (the live window had 35: three thinking passes and 32 in the spell).
REPLAY_PASSES = 2


def test_the_window_replayed_runs_only_the_passes_pressure_allows(store, tmp_path):
    fixture = json.loads(FIXTURE.read_text())
    seed_items(store, fixture["items"])
    #: THE LIVE ROW AS IT MOVED: each live asked.pass set its ask's
    #: last_pass_at to its mull's `at`. Its wants are taken out of each
    #: occasion's recorded value and the replay's own put in their place.
    run_at = {m["run_id"]: float(m["at"]) for m in fixture["mulls"] if m.get("run_id")}
    live_passes = sorted(fixture["passes"], key=lambda p: p["ledger_id"])
    down = [s for s in fixture["spells"] if s["event"] == "engine.down" and s["tier"] == "a"]

    def spell_of(clock: list[float]) -> Any:
        def read(tier: str = "a") -> int | None:
            for s in down:
                if tier == s["tier"] and clock[0] >= float(s["at"]):
                    return int(s["spell"])
            return None
        return read

    with Store.open(tmp_path / "live-row.db") as live:
        seed_items(live, fixture["items"])
        drive = Drive()
        launcher = Launcher(store, drive, epoch(fixture["occasions"][0]["ts"]))
        drive.spell_of = spell_of(launcher.t)
        afforded = 0
        gated = 0

        async def run() -> None:
            nonlocal afforded, gated
            for occ in fixture["occasions"]:
                now = float(epoch(occ["ts"]))
                for p in live_passes:
                    if p["ledger_id"] < occ["ledger_id"] and p.get("_applied") is None:
                        asked.note_pass(live, f"asked.{p['id']}", now=run_at[p["run_id"]])
                        p["_applied"] = True
                value = float(occ["value"]) - asked_sum(live, now) + asked_sum(store, now)
                if not occ["chosen"] or value < float(occ["floor"]):
                    continue
                afforded += 1
                others = [w for w in occ["wants"] if not w.startswith(asked.WANT_PREFIX)]
                mine = [k for k, v in asked.held_wants(store, now) if v > 0.0]
                launcher.t[0] = now
                got = await launcher.mull(now, others + mine)
                gated += got.get("admission") == "engine_down"

        asyncio.run(run())

    passes = len(drive.requests)
    assert passes <= REPLAY_PASSES, f"{passes} passes; pressure allows {REPLAY_PASSES}"
    assert passes == REPLAY_PASSES
    worked = [p["id"] for p in ledger_events(store, "asked.pass")]
    assert sorted(worked) == ["t55029", "t55084"], "one pass on each ask"
    spell_at = float(down[0]["at"])
    ran = ledger_events(store, "mind.inner_life.mull")
    assert ran and all(float(r["at"]) < spell_at for r in ran), \
        "no mull at all after engine.down"
    assert len(turn_rows(store)) == 2 * passes
    assert afforded == passes + gated
