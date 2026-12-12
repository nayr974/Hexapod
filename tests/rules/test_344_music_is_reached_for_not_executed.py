"""BRIEF 344: music is reached for, not executed. `personality.md` 4.4.

**HIS DESIGN, IN HIS WORDS** (RYAN-DECISIONS 132, 2026-10-31): "yes, I want it
to be something it reaches for not a rule. I want it to deliverate on what
might relieve it's own restlesness and choose music, and then pick the music to
play". So the robot does not start music because a rule's conditions are met:
it notices its own restlessness, deliberates (`mind_relief`, Tier B) about what
would relieve it, sometimes concludes music would -- and names what. His rule
(the zone, the window, somebody present, no conversation, 343's hold) stays
exactly where it was, as the BOUNDS.

**THE LIVE SYMPTOM, AND IT IS DRIVEN HERE RATHER THAN ASSUMED GONE.** 343
measured the flap off the real arithmetic: `start` writes `last[name] = now`,
so music in force was damped against itself, lost the next tick to undamped
watching (0.508 against 1.0), was stopped with a real transport stop, and won
back the tick after (0.517 against 0.254). `test_THE_CHURN_HE_HEARD_...` drives
that sequence on this code -- and the NEW form 344's own term would have given
it (the start discharges the restlessness music now rides) -- and counts the
transport stops: none.

**THE MODEL IS REACHED THROUGH THE REAL CLIENT, AND ONLY THE SOCKET IS
SCRIPTED** (`relief_bench`, brief 332's method). What that leaves unproven:
whether the LIVE Tier B, given `relief.SYSTEM` and this prompt, returns an
object matching `relief.SCHEMA`. Only the first live pass can settle it.

**FOUR STATES WHERE THERE ARE FOUR**: declined (the refractory, nothing
asked), ran and chose against music, ran and chose music, and the model
unreachable -- which must never read as "the robot decided not to play
music". `test_THE_FOUR_STATES_NEVER_COLLAPSE` drives all four on one robot.

**NO DATE LITERAL.** The day is read off a row the store stamped with its own
clock (`in_window`), and the hour is his rule's own `MUSIC_FROM_H + 1`, so
`make test-clock` moves the whole file and no arm with it.

**NOBODY PLAYS MUSIC HERE.** The Roon side is 343's scripted core under the
REAL executors; nothing reaches a core, a zone or the live Tier B.

**EVERY ARM WAS SEEN TO FAIL** on the pre-344 tree (origin/main `8c606042d`'s
`brain/src` and `mind/src`, with only the new pure `mind/relief.py` added so
the module imports): the picker started music on the constant, nothing asked,
`run_relief` and the health block did not exist, and the in-force activity
was damped against itself.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from datetime import datetime
from datetime import time as _time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.gateway import ModelGateway
from brain.mind_loop import activities as act
from brain.mind_loop import inner_life, reflective
from brain.store import Store
from mind.common import epoch, read_state, write_state

from mind import relief
from tests.rules import relief_bench
from tests.rules.test_318_the_robot_has_its_own_business import FakeReading, quiet_scene
from tests.rules.test_332_the_two_built_off_faculties_run import _header_table
from tests.rules.test_343_music_he_stopped_stays_stopped import (
    Config,
    FakeMind,
    FakeRelay,
    RealTools,
    ScriptedCore,
    seed_last_played,
    seed_restless,
    seed_room,
)

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)
TICK_S = 10.0
RESTLESS = 0.9


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 never has a brain store."""
    with Store.open(tmp_path / "bench-344.db") as handle:
        yield handle


def in_window(store: Any) -> float:
    """Inside his rule, on the day the STORE'S OWN CLOCK says it is.

    One row is appended and its `ts` -- stamped by `Store.append`, never by
    this file -- names the day; the hour is his rule's `MUSIC_FROM_H + 1` in
    the robot's zone. A literal date here would be a fuse under `make
    test-clock`.
    """
    store.append("turns", {"session_id": "bench-344", "turn_seq": 1,
                           "role": "user", "text": "(the day's anchor)"},
                 writer="test.344")
    rows = store.query("turns", order="id desc", limit=1)
    stamped = epoch(rows[0].get("ts"))
    assert stamped is not None
    day = datetime.fromtimestamp(float(stamped), TZ).date()
    hour = act.MUSIC_FROM_H + 1.0
    return datetime.combine(day, _time(int(hour), int(round((hour % 1) * 60))),
                            tzinfo=TZ).timestamp()


def build(store: Any, now: float, *replies: dict[str, Any] | None,
          delay_s: float = 0.0, refuse: bool = False,
          config: reflective.ReflectiveConfig | None = None,
          reading: Any = None, core: ScriptedCore | None = None,
          arrived: asyncio.Event | None = None, hold: asyncio.Event | None = None,
          ) -> tuple[act.Activities, RealTools, list[dict[str, Any]]]:
    """One robot: the activity layer, the REAL reflective faculty and client
    (socket scripted), and 343's real Roon executors over a scripted core."""
    mind = FakeMind(store=store, clock=now, config=Config(),
                    asleep=lambda: False, rest_depth=lambda: 0.0,
                    inner_life=reading)
    transport, sent = relief_bench.engine(*replies, delay_s=delay_s, refuse=refuse,
                                          arrived=arrived, hold=hold)
    relief_bench.wire(mind, transport, config=config)
    tools = RealTools(core, store=store)
    relay = FakeRelay()
    task = act.Activities(mind, gaze_set=relay.set, gaze_read=relay.read, tool=tools)
    return task, tools, sent


def seed(store: Any, now: float, *, restless: float = RESTLESS) -> None:
    """Every clause of his rule passing: last played, somebody here, restless."""
    seed_last_played(store, now)
    seed_room(store, now)
    seed_restless(store, now, level=restless)


async def tick(task: act.Activities, store: Any, when: float) -> dict[str, Any]:
    """One tick at `when` (room re-seeded for its freshness), then let a
    deliberation asked on it finish -- consumed by the NEXT tick, as live."""
    task.mind.clock = when
    seed_room(store, when)
    out = await task.tick()
    await relief_bench.settle(task)
    return out


def rows(store: Any, event: str) -> list[dict[str, Any]]:
    out = []
    for row in store.query("ledger", where={"source": act.LEDGER_SOURCE},
                           order="id asc", limit=500):
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == event:
            out.append(payload)
    return out


def roon(tools: RealTools) -> list[str]:
    return [n for n in tools.order() if n.startswith("roon_")]


# --------------------------------------------- 0. the damper and the churn


def test_THE_ACTIVITY_IN_FORCE_IS_NOT_DAMPED_AGAINST_ITSELF():
    """Build step (0), pure. MUTATION (the pre-344 code): `damping` ignores
    `current`, so music started this instant reads `DAMP_FLOOR`."""
    now = 1_000_000.0
    r = act.Readings(current=act.MUSIC, last={act.MUSIC: now})
    assert act.damping(act.MUSIC, r, now) == 1.0
    #: and it IS damped the moment it has stopped
    stopped = dataclasses.replace(r, current=None)
    assert act.damping(act.MUSIC, stopped, now) == pytest.approx(act.DAMP_FLOOR)


@pytest.mark.asyncio
async def test_THE_CHURN_HE_HEARD_IS_GONE_AND_NOT_MOVED(store):
    """**The live symptom, on the new code: music, once chosen, is not stopped.**

    The sequence 343 measured -- start, the next tick, the tick after -- and
    then the NEW costume this brief's own term would give it: the start
    discharges the restlessness music rides, so when the drives tick next
    reads the need near zero, a picker that only weighed terms would prefer
    watching (1.0 against 0.0) and stop the album. Both are driven; the
    transport stops are counted off the REAL executors' calls: zero.
    """
    now = in_window(store)
    seed(store, now)
    task, tools, _sent = build(store, now, relief_bench.music("Neil Young"))
    assert (await tick(task, store, now))["status"] == "deliberating"
    started = await tick(task, store, now + TICK_S)
    assert started["status"] == "started" and started["activity"] == act.MUSIC

    #: 343's two ticks: under the old damper the first of these stopped it.
    for step in (2, 3):
        out = await tick(task, store, now + step * TICK_S)
        assert out == {"status": "kept", "activity": act.MUSIC}, out

    #: The start discharged the need; the drives tick reads it at zero.
    seed_restless(store, now + 4 * TICK_S, level=0.0)
    r = await task.readings(now + 4 * TICK_S)
    assert act.choose(r, now + 4 * TICK_S).name == act.WATCH, (
        "the arm needs the picker to PREFER watching once the need is met")
    for step in (4, 5, 6):
        out = await tick(task, store, now + step * TICK_S)
        assert out["status"] == "kept" and out["activity"] == act.MUSIC, out

    assert "roon_transport" not in roon(tools), "the picker stopped its own music"
    assert rows(store, act.EVENT_STOP) == []
    assert len(rows(store, act.EVENT_START)) == 1


# ------------------------------------------------- 1. the term is the need


@pytest.mark.asyncio
async def test_RESTLESSNESS_ZERO_NEVER_OFFERS_MUSIC_THOUGH_HIS_RULE_PASSES(store):
    """Build step (1). MUTATION (the pre-344 code): music's term is the
    constant 1.0 at weight 2.0, so it wins by default here."""
    now = in_window(store)
    seed(store, now, restless=0.0)
    task, tools, sent = build(store, now, relief_bench.music())
    r = await task.readings(now)
    assert act.music_refusal(r) is None, "every clause of his rule passes"
    assert act.AVAILABLE[act.MUSIC](r) is True
    assert act.pressure_of(act.MUSIC, r, now) == 0.0
    out = await tick(task, store, now)
    assert out["status"] == "started" and out["activity"] == act.WATCH
    assert sent == [] and roon(tools) == []
    assert task.relief["asked"] == 0


# -------------------------------------------------- 2. it asks, then picks


@pytest.mark.asyncio
async def test_RESTLESS_IT_ASKS_ONCE_AND_PLAYS_WHAT_IT_NAMED_WITH_ITS_WHY(store):
    """Build steps (2) and (3): one deliberation, its row, its thought, and
    the start row carrying its sentence. The artist is one the robot named in
    its own words -- not the last played -- so the play is the deliberation's
    and not the join's."""
    now = in_window(store)
    seed(store, now)
    why = "something warm and slow would settle me"
    thought = "I keep glancing at the door. I want something to listen to."
    task, tools, sent = build(store, now, relief_bench.music(
        "Nick Drake", "artist", why=why, thought=thought))

    first = await tick(task, store, now)
    assert first["status"] == "deliberating" and first.get("asked") is True
    assert roon(tools) == [], "asking is not playing, and not a look at the zone"
    assert len(sent) == 1

    out = await tick(task, store, now + TICK_S)
    assert out["status"] == "started" and out["activity"] == act.MUSIC
    assert len(sent) == 1, "asked ONCE"
    assert roon(tools) == ["roon_now_playing", "roon_volume", "roon_play_music"]
    assert tools.named("roon_play_music")[0]["query"] == "Nick Drake"
    assert tools.named("roon_play_music")[0]["type"] == "artist"

    start = rows(store, act.EVENT_START)[-1]
    assert start["why"] == why
    assert start["music"]["content"] == {"type": "artist", "query": "Nick Drake",
                                         "from": relief.FROM_ITS_OWN}
    assert start["relief"]["choice"] == act.MUSIC
    deliberation = rows(store, act.EVENT_RELIEF)
    assert len(deliberation) == 1
    row = deliberation[0]
    assert row["outcome"] == reflective.RAN and row["choice"] == act.MUSIC
    assert row["why"] == why and row["acted"] == "started music"
    assert row["content"]["query"] == "Nick Drake"
    assert row["trigger"] and isinstance(row["latency_s"], float)
    assert row["thought"] == thought and row["thought_noted"] is True
    #: (3): the THOUGHT reaches `last_thought` as the inner life's lines do.
    noted = (read_state(store, inner_life.STATE) or {})[inner_life.LAST_THOUGHT]
    assert noted["text"] == thought and noted["trigger"] == "relief"


@pytest.mark.asyncio
async def test_THE_REQUEST_IS_THE_REAL_CLIENTS_WITH_RELIEFS_OWN_SCHEMA(store):
    """The request half, off the body the REAL gateway sent: Tier B, priority
    1, `relief.SCHEMA` as the json_schema, the robot's own context in the
    prompt -- the candidates the join assembled, the hour, who is here."""
    now = in_window(store)
    seed(store, now)
    task, _tools, sent = build(store, now, relief_bench.music())
    assert type(task.mind.gateway) is ModelGateway
    assert task.mind.gateway.complete_json.__func__ is ModelGateway.complete_json
    await tick(task, store, now)
    body = sent[0]
    assert body["model"] == "tier-b" and body["priority"] == relief.PRIORITY == 1
    assert body["response_format"]["json_schema"]["schema"] == relief.SCHEMA
    assert body["response_format"]["json_schema"]["name"] == relief.NAME
    assert body["messages"][0]["content"] == relief.SYSTEM
    prompt = body["messages"][1]["content"]
    assert "Neil Young" in prompt, "the join's candidates are shown"
    assert "18:00" in prompt and "1 known" in prompt
    assert "What you could do instead: watch, doze, nothing" in prompt, (
        "the options offered are the ones available now")
    assert task.mind.reflective.counters["relief"] == {reflective.RAN: 1}


@pytest.mark.asyncio
async def test_AN_ANSWER_CHOOSING_READ_STARTS_READING_AND_NO_ROON_CALL(store):
    """The deliberation is a real choice: the picker leaned music (reading was
    damped, having just stopped) and the robot chose to read instead."""
    now = in_window(store)
    seed(store, now)
    quiet_scene(store, now)
    write_state(store, act.STATE, {"activity": None, "last": {act.READ: now - 60.0}},
                writer="test.344")
    task, tools, _sent = build(store, now, relief_bench.other("read"),
                               reading=FakeReading(store, now))
    r = await task.readings(now)
    assert act.AVAILABLE[act.READ](r) and act.choose(r, now).name == act.MUSIC
    assert (await tick(task, store, now))["status"] == "deliberating"
    out = await tick(task, store, now + TICK_S)
    if task._reading is not None:
        await task._reading
    assert out["status"] == "started" and out["activity"] == act.READ
    assert roon(tools) == [], "no roon_ call of any kind"
    assert rows(store, act.EVENT_START)[-1]["why"] == relief_bench.other("read")["why"]
    assert task.relief["chose_other"] == 1 and task.relief["chose_music"] == 0


# --------------------------------------------- 4. no answer starts no music


class _BudgetOnArrival:
    """`asyncio` as `reflective` sees it, but its `wait_for` at the relief
    budget times out when the engine has the request (`arrived`), never on
    the wall clock. Every other name (and every other `wait_for`) is the
    real one."""

    def __init__(self, arrived: asyncio.Event, budget: float) -> None:
        self._arrived = arrived
        self._budget = budget

    def __getattr__(self, name: str) -> Any:
        return getattr(asyncio, name)

    async def wait_for(self, aw: Any, timeout: float | None) -> Any:
        if timeout != self._budget:
            return await asyncio.wait_for(aw, timeout)
        task = asyncio.ensure_future(aw)
        waiter = asyncio.ensure_future(self._arrived.wait())
        await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
        waiter.cancel()
        if task.done():
            return task.result()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        raise TimeoutError


@pytest.mark.asyncio
async def test_NO_ANSWER_WITHIN_THE_BUDGET_STARTS_NO_MUSIC_AND_SAYS_WHY(store, monkeypatch):
    """Build step (4). The engine is slower than the budget: the pass is cut,
    the ATTEMPT is stamped (not the refractory), no music, and the tick falls
    through to the best activity that is not music, saying why.

    BRIEF 971 RIDER, THE LOAD FLAKE, FOR CAUSE: the budget is
    `asyncio.wait_for` around the WHOLE pass (`reflective`'s attempt), and the
    pass reads the store and builds its prompt before it sends. At 0.05 s of
    wall clock, a starved CPU (973's full-suite gate; here, pinned to one CPU
    at nice 10 beside three busy loops: 4 of 5 red) spent the budget before
    the request left, so the engine was never asked (`sent` empty). The
    budget now runs out on an EVENT: the engine sets `arrived` when the
    request reaches it and holds its answer (`hold`, never set); the
    faculty's own `wait_for` (only reflective's, at the relief budget) times
    out then. Same outcome, same words, no wall race."""
    monkeypatch.setattr(relief, "TIMEOUT_S", 0.05)
    arrived, hold = asyncio.Event(), asyncio.Event()
    monkeypatch.setattr(reflective, "asyncio", _BudgetOnArrival(arrived, relief.TIMEOUT_S))
    now = in_window(store)
    seed(store, now)
    task, tools, sent = build(store, now, relief_bench.music(), arrived=arrived, hold=hold)
    assert (await tick(task, store, now))["status"] == "deliberating"
    out = await tick(task, store, now + TICK_S)
    assert out["status"] == "started" and out["activity"] == act.WATCH
    assert out["relief"]["outcome"] == reflective.UNREACHABLE
    assert out["relief"]["why"] == "no answer within 0.05 s"
    assert out["relief"]["choice"] is None
    assert "roon_play_music" not in roon(tools)
    assert task.relief["refused"] == 1 and task.relief["chose_other"] == 0
    assert task.mind.reflective.counters["relief"] == {reflective.UNREACHABLE: 1}
    assert len(sent) == 1


# ----------------------------------------- 5. the refractory, and the knob


@pytest.mark.asyncio
async def test_A_SECOND_PICK_INSIDE_600_S_ASKS_NOTHING_AND_PLAYS_NOTHING(store, monkeypatch):
    """The refractory is the faculty's, stamped by `_pass_once` on a run, and
    the decline is decided before any task -- so it asks nothing at all.
    BRIEF 484 (9): at a PLAIN want (the restless level's lift held at 1 here;
    `test_484` drives the lift), the pressure's half-life is the old 600 s."""
    from brain.mind_loop import activities as act_mod

    monkeypatch.setattr(act_mod, "relief_want", lambda _r: 1.0)
    now = in_window(store)
    seed(store, now)
    task, tools, sent = build(store, now, relief_bench.other("nothing"),
                              relief_bench.music())
    await tick(task, store, now)
    first = await tick(task, store, now + TICK_S)
    assert first["relief"]["choice"] == "nothing"
    assert len(sent) == 1

    #: Every later tick inside the refractory: the picker still leans music,
    #: and nothing is asked and nothing played.
    stamped = now
    for when in (now + 2 * TICK_S, stamped + relief.REFRACTORY_S - 1.0):
        out = await tick(task, store, when)
        assert len(sent) == 1, "asked inside the refractory"
        assert out.get("relief", {}).get("declined") in (None, reflective.REFRACTORY)
    assert "roon_play_music" not in roon(tools)
    assert task.counters.get("relief_declined", 0) >= 1

    #: And past it the robot may reach again.
    out = await tick(task, store, stamped + relief.REFRACTORY_S + 1.0)
    assert out["status"] == "deliberating" and len(sent) == 2


@pytest.mark.asyncio
async def test_THE_KNOB_OFF_LEAVES_MUSIC_UNAVAILABLE_ENTIRELY(store):
    """`BRAIN_MIND_RELIEF=0`: the robot cannot reach, so music is not on offer
    at all -- never started by the picker as a fallback."""
    now = in_window(store)
    seed(store, now)
    off = reflective.ReflectiveConfig.from_env({"BRAIN_MIND_RELIEF": "0"})
    assert off.relief is False and reflective.ReflectiveConfig().relief is True
    task, tools, sent = build(store, now, relief_bench.music(), config=off)
    r = await task.readings(now)
    assert r.relief_wired is False
    assert act.AVAILABLE[act.MUSIC](r) is False
    assert act.music_unavailable_why(r) == "the relief deliberation is off"
    assert act.music_refusal(r) is None, "his rule itself is untouched"
    for step in range(3):
        out = await tick(task, store, now + step * TICK_S)
        assert out.get("activity") != act.MUSIC
    assert sent == [] and roon(tools) == []


# ------------------------------------------ the four states, on one robot


@pytest.mark.asyncio
async def test_THE_FOUR_STATES_NEVER_COLLAPSE(store):
    """Declined, ran-and-chose-against, ran-and-chose-music, unreachable.

    One robot, three deliberations and one decline, and each reads as itself
    on every surface: the tick's word, the reflective outcome counter, the
    `mind.relief` row, and the health block. An unreachable model is
    `refused`, NEVER `chose_other`."""
    now = in_window(store)
    seed(store, now)
    task, tools, sent = build(store, now, None, refuse=True)

    #: (a) UNREACHABLE: the connection is refused at the socket.
    await tick(task, store, now)
    a = await tick(task, store, now + TICK_S)
    assert a["relief"]["outcome"] == reflective.UNREACHABLE and a["relief"]["choice"] is None

    #: (b) DECLINED inside the retry floor after an unreachable tier: asks nothing.
    b = await tick(task, store, now + 2 * TICK_S)
    assert b["relief"]["declined"] == reflective.UNREACHABLE and len(sent) == 1

    #: (c) RAN AND CHOSE AGAINST MUSIC, once the tier answers again.
    transport, sent2 = relief_bench.engine(relief_bench.other("doze"), relief_bench.music())
    task.mind.reflective.gateway = relief_bench.gateway(transport)
    later = now + reflective.RETRY_S + 1.0
    await tick(task, store, later)
    c = await tick(task, store, later + TICK_S)
    assert c["relief"]["outcome"] == reflective.RAN and c["relief"]["choice"] == "doze"

    #: (d) DECLINED on the refractory, then (e) RAN AND CHOSE MUSIC past it.
    d = await tick(task, store, later + 2 * TICK_S)
    assert d["relief"]["declined"] == reflective.REFRACTORY
    past = later + TICK_S + relief.REFRACTORY_S + 1.0
    await tick(task, store, past)
    e = await tick(task, store, past + TICK_S)
    assert e["status"] == "started" and e["activity"] == act.MUSIC

    assert len(sent) == 1 and len(sent2) == 2
    assert task.mind.reflective.counters["relief"] == {
        reflective.UNREACHABLE: 1, reflective.RAN: 2}
    outcomes = [(x["outcome"], x["choice"]) for x in rows(store, act.EVENT_RELIEF)]
    assert outcomes == [(reflective.UNREACHABLE, None), (reflective.RAN, "doze"),
                        (reflective.RAN, act.MUSIC)]
    block = task.health()["relief"]
    assert (block["asked"], block["chose_music"], block["chose_other"],
            block["refused"]) == (3, 1, 1, 1)


@pytest.mark.asyncio
async def test_A_PLAY_THE_LIBRARY_REFUSES_IS_COUNTED_AND_NOT_RETRIED(store):
    """A scripted core whose library lacks the pick, so the play is refused
    honestly by the real executor. It is counted, and nothing plays again
    inside the refractory -- there is no retry without a new deliberation.

    351 CHANGED THIS ARM'S FIRST HALF, deliberately: until 351 the refused
    play still put MUSIC in force with `played: false` (the defect), and this
    arm asserted that and stopped it by hand. Now nothing is in force and the
    tick says `refused`; the retry half is unchanged."""
    now = in_window(store)
    seed(store, now)
    task, tools, sent = build(store, now, relief_bench.music(), relief_bench.music(),
                              core=ScriptedCore(library=frozenset()))
    await tick(task, store, now)
    out = await tick(task, store, now + TICK_S)
    assert out["status"] == "refused" and out["activity"] is None
    assert task.counters.get("play_refused") == 1
    for step in (3, 4, 5):
        await tick(task, store, now + step * TICK_S)
    assert len(tools.named("roon_play_music")) == 1 and len(sent) == 1


# ------------------------------------------------------- the surfaces


@pytest.mark.asyncio
async def test_THE_HEALTH_BLOCK_CARRIES_THE_SIX_FIELDS(store):
    """Six until 351, which added `play_refused` (a pick the play refused)."""
    now = in_window(store)
    seed(store, now)
    task, _tools, _sent = build(store, now, relief_bench.music(why="to settle"))
    assert set(task.health()["relief"]) == {
        "asked", "chose_music", "chose_other", "refused", "play_refused",
        "last_at", "last_why"}
    await tick(task, store, now)
    await tick(task, store, now + TICK_S)
    block = task.health()["relief"]
    assert block["asked"] == 1 and block["chose_music"] == 1
    assert block["last_why"] == "to settle" and block["last_at"]


def test_THE_REFLECTIVE_TABLE_ROW_EXISTS_AND_IS_THE_CODE():
    """Pinned: the row is parsed and every cell checked against the code."""
    row = _header_table()["mind_relief"]
    cadence, refract, phase, _cap, knob, default, tier = row
    assert cadence == "asked" and reflective.RELIEF_JOB in reflective.ON_DEMAND
    assert reflective.RELIEF_JOB not in {s.name for s in reflective.JOB_SPECS}
    assert reflective.RELIEF_JOB not in reflective.ARMED
    assert "relief" not in reflective.PHASES
    assert refract == f"{relief.REFRACTORY_S:.0f} s" == "600 s"
    assert phase == "0" and relief.OFFSET_S == 0.0
    assert knob == "`BRAIN_MIND_RELIEF`" == f"`{reflective.KNOB_OF['relief']}`"
    assert default == "on" and relief.ENABLED_DEFAULT is True
    assert tier == f"{relief.TIER}/{relief.PRIORITY}" == "b/1"
    #: NOT in the reflective arm budget, as replay is not: it mints nothing.
    from mind import residents
    assert not any(p.startswith("relief") for p in residents.ARM_PREFIXES)


def test_CONTENT_FOR_SAYS_THE_ONE_MODEL_CALL_IS_THE_DELIBERATION():
    """Build step (6), on the docstring the overrule is about -- and the
    overrule does not spread: the candidates are still a join."""
    doc = " ".join((act.content_for.__doc__ or "").split())
    assert "the ONE model call is the deliberation" in doc
    assert "stays a join and never a model call" in doc
    assert "by a join" in (act.music_candidates.__doc__ or "")
