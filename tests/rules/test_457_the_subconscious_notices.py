"""BRIEF 457: the subconscious notices.

A pass is started by a row, never by a tick; one at a time, the rows that
arrive during a pass waiting for the next; an unchanged key starts nothing; no
pass during speech and a new onset closes one in flight; one frame on a visual
start and none on a spoken one; six kinds, each with a named reader; an invalid
line is `nothing`; the duplicate guard, the overheard rule and the stranger
rule; the line in his turn; and the knob off changes nothing.

Every instant is derived from a row this file seeds; no date literal. The
store is a tmp_path file that is not named `hexapod.db`. The Tier B client is
faked; no model is called.
"""

from __future__ import annotations

import asyncio
import importlib
from typing import Any

import pytest
from brain.store import Store
from mind.common import append_ledger, epoch, iso, read_state, write_state

SESSION = "bench-457"


def sc():
    """The faculty's module, imported per test so each one fails on its own
    before the module exists."""
    return importlib.import_module("brain.mind_loop.subconscious")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-457.db") as handle:
        yield handle


def seeded_now(store) -> float:
    append_ledger(store, "route", {"event": "bench.457.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    return float(ts)


def present(store, now: float, *, names=("Ryan",), unknowns: int = 0) -> None:
    store.set("state", "room_now", {"json": {
        "ts": iso(now), "camera_ok": True, "people": len(names), "names": list(names),
        "unknowns": unknowns}}, writer="test")


def sev(store, text: str = "Ryan picks up a green mug", salience: float = 0.7) -> int:
    return append_ledger(store, "perception", {
        "event": "sev_event", "emitted": True, "text": text, "salience": salience,
        "novelty": 0.8}, writer="test")


def said(store, text: str = "I think I'll make tea", source: str = "voice") -> int:
    return store.append("turns", {"session_id": SESSION, "role": "user",
                                  "source": source, "text": text}, writer="test")


class Gateway:
    """The Tier B client, faked: scripted replies, an optional gate."""

    def __init__(self, replies: list[Any], gate: asyncio.Event | None = None) -> None:
        self.replies = list(replies)
        self.gate = gate
        self.calls: list[Any] = []
        self.cancelled = 0

    async def complete_json(self, req: Any) -> Any:
        self.calls.append(req)
        try:
            if self.gate is not None:
                await self.gate.wait()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        return self.replies.pop(0) if self.replies else {
            "thought": "", "kind": "nothing", "strength": 0, "touches": "", "feeling": ""}


class Mind:
    def __init__(self, store, now_box: list[float], gateway: Any, *, on: bool = True) -> None:
        from brain.mind_loop.loop import MindConfig

        self.store = store
        self.gateway = gateway
        self.config = MindConfig(subconscious=on, session_id=SESSION)
        self._box = now_box
        self.camera_config = None

    def now(self) -> float:
        return self._box[0]


class Onset:
    def __init__(self) -> None:
        self.busy = False
        self.seq = 1

    def __call__(self) -> tuple[bool, int | None]:
        return self.busy, self.seq


def thought(kind: str, strength: int = 5, text: str = "he picked the green mug back up",
            touches: str = "", feeling: str = "", meets: str = "") -> dict[str, Any]:
    return {"thought": text, "kind": kind, "strength": strength, "touches": touches,
            "meets": meets, "feeling": feeling}


async def call_out(gw, n: int = 1) -> None:
    """BRIEF 924: the pass reads his turns on a worker thread before its call
    (`exchange`, BRIEF 600), so no count of loop turns or fixed sleep promises
    the call is out; the 12-10 nightly's shuffled order (seed 1020792568) found
    it not out after 10 ms. Wait for the call itself (bounded: 2 s)."""
    for _ in range(200):
        if len(gw.calls) >= n:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"the pass's call was not out after 2 s ({len(gw.calls)} of {n})")


def bench(store, replies, *, gate=None, frame=None, onset=None, speaking=None):
    now = seeded_now(store)
    box = [now]
    present(store, now)
    gw = Gateway(replies, gate)
    mind = Mind(store, box, gw)
    fac = sc().Subconscious(mind, onset=onset or Onset(),
                            speaking=speaking or (lambda: False),
                            frame=frame, room_text=lambda _now: "ROOM: Ryan at the desk")
    fac.read_rows(now)  # first sight adopts the cursor
    return fac, gw, box


def rows(store) -> list[dict[str, Any]]:
    mod = sc()
    return [r["json"] for r in store.query("ledger", where={"source": mod.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == mod.LEDGER_EVENT]


def user_text(req) -> str:
    content = req.messages[-1]["content"]
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") for p in content if p.get("type") == "text")


def images(req) -> int:
    content = req.messages[-1]["content"]
    if isinstance(content, str):
        return 0
    return sum(1 for p in content if p.get("type") == "image_url")


# ----------------------------------------------------------- one at a time


@pytest.mark.asyncio
async def test_a_second_event_during_a_pass_waits_and_both_are_taken_by_the_next(store):
    gate = asyncio.Event()
    fac, gw, box = bench(store, [thought("notice"), thought("feel", text="a new song")],
                         gate=gate)
    first = sev(store)
    got = await fac.run()
    assert got["started"] is True and fac.in_flight
    await call_out(gw)  # the call is out
    second = sev(store, "Ryan sets the mug down by the keyboard")
    third = said(store, "where did I put my keys")
    got = await fac.run()
    assert got["started"] is False, "a pass is in flight: the rows wait"
    assert len(fac.waiting) == 2
    assert len(gw.calls) == 1
    gate.set()
    await fac._task
    assert len(gw.calls) == 2
    events = user_text(gw.calls[1]).split("EVENTS\n", 1)[1].split("\nROOM", 1)[0]
    #: BRIEF 956 REWORK: his turn is pointed at by its line in THE TALK.
    assert "sets the mug down" in events and "- line 1, in THE TALK below" in events
    assert third
    assert "picks up a green mug" not in events
    cited = [{(c["table"], c["id"]) for c in r["cites"]} for r in rows(store)]
    assert cited == [{("ledger", first)}, {("ledger", second), ("turns", third)}]
    assert fac.waiting == []


@pytest.mark.asyncio
async def test_no_row_starts_nothing(store):
    fac, gw, _box = bench(store, [])
    got = await fac.run()
    assert got == {"events": 0, "waiting": 0, "started": False}
    assert gw.calls == []


@pytest.mark.asyncio
async def test_an_unchanged_key_starts_nothing(store):
    fac, gw, _box = bench(store, [thought("notice")])
    sev(store)
    await fac.run()
    await fac._task
    assert len(gw.calls) == 1
    #: BRIEF 468 (1): the same sight again this visit is `seen` before the
    #: key is asked; with the visit's descriptions cleared the key decides.
    cursor = dict(read_state(store, sc().CURSOR_STATE) or {})
    write_state(store, sc().CURSOR_STATE, {**cursor, sc().VISIT_KEY: []}, writer="test")
    sev(store)  # the same thing again, under a new row id, in the same room
    await fac.run()
    if fac._task is not None:
        await fac._task
    assert len(gw.calls) == 1, "an unchanged key made a call"
    assert fac.health_state.counters["deduped"] == 1


# ------------------------------------------------------------- the speech


@pytest.mark.asyncio
async def test_no_pass_starts_while_speech_is_in_flight(store):
    onset = Onset()
    speaking = [False]
    fac, gw, _box = bench(store, [thought("notice")], onset=onset,
                          speaking=lambda: speaking[0])
    onset.busy = True
    sev(store)
    got = await fac.run()
    assert got["started"] is False and len(fac.waiting) == 1
    onset.busy = False
    speaking[0] = True  # his turn ended; the robot's reply is playing
    got = await fac.run()
    assert got["started"] is False and gw.calls == []
    speaking[0] = False
    got = await fac.run()
    assert got["started"] is True
    await fac._task
    assert len(gw.calls) == 1


@pytest.mark.asyncio
async def test_a_new_onset_closes_a_pass_in_flight_and_its_events_return(store):
    onset = Onset()
    gate = asyncio.Event()  # never set: the call would hang
    fac, gw, _box = bench(store, [thought("notice")], onset=onset, gate=gate)
    row = sev(store)
    await fac.run()
    await call_out(gw)  # the call is out
    onset.busy, onset.seq = True, onset.seq + 1
    await asyncio.wait_for(fac._task, timeout=2.0)
    assert gw.cancelled == 1, "the call's own task was not cancelled"
    assert rows(store) == [], "an aborted pass wrote a thought"
    assert [(e.table, e.row_id) for e in fac.waiting] == [("ledger", row)]
    assert fac.health_state.last_error == "aborted_for_voice"


@pytest.mark.asyncio
async def test_a_failed_pass_writes_no_thought_and_its_events_return(store):
    class Down(Gateway):
        async def complete_json(self, req):
            self.calls.append(req)
            raise ConnectionError("tier b down")

    now = seeded_now(store)
    present(store, now)
    gw = Down([])
    fac = sc().Subconscious(Mind(store, [now], gw), onset=Onset(), speaking=lambda: False,
                            room_text=lambda _n: "ROOM")
    fac.read_rows(now)
    sev(store)
    await fac.run()
    await fac._task
    assert rows(store) == [] and len(fac.waiting) == 1
    assert "tier b down" in str(fac.health_state.last_error)
    got = await fac.run()  # no new row: the failure does not restart itself
    assert got["started"] is False and len(gw.calls) == 1


# -------------------------------------------------------------- the frame


@pytest.mark.asyncio
async def test_a_visual_start_carries_one_image_and_a_spoken_one_none(store):
    frames = []

    def frame():
        frames.append(1)
        return "data:image/jpeg;base64,AAAA"

    fac, gw, _box = bench(store, [thought("notice"), thought("feel", text="tea, then")],
                          frame=frame)
    sev(store)
    await fac.run()
    await fac._task
    said(store, "I think I'll make tea")
    await fac.run()
    await fac._task
    assert [images(c) for c in gw.calls] == [1, 0]
    assert len(frames) == 1
    req = gw.calls[0]
    #: BRIEF 467 (2): the cap is derived from the schema's longest line.
    #: BRIEF 721: the subconscious THINKS (it was temperature 0.3).
    assert (req.tier, req.priority, req.max_tokens, req.temperature) == (
        "b", 1, sc().token_cap(), 0.7)
    #: BRIEF 924 (rider): a structured call sends no presence penalty (0).
    assert (req.top_p, req.top_k, req.presence_penalty) == (0.8, 20, 0.0)
    assert req.deadline_s <= 3.0 and req.tags["consumer"] == "subconscious"
    assert [r["frame"] for r in rows(store)] == [True, False]


# --------------------------------------------------------------- the kinds


def test_every_kind_has_a_named_reader():
    mod = sc()
    assert set(mod.READERS) == set(mod.KINDS)
    assert mod.KINDS == ("nothing", "feel", "notice", "connect", "wonder", "mull")
    assert all(str(mod.READERS[k]).strip() for k in mod.KINDS)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["nothing", "feel", "notice", "connect", "wonder", "mull"])
async def test_each_kinds_effect_writes_its_row(store, kind):
    from brain.mind_loop import inner_life as il

    feeling = "curious" if kind == "feel" else ""
    text = ("why does he keep moving that mug" if kind == "wonder"
            else "he picked the green mug back up")
    write_state(store, "mind.mood", {"valence": 0.0, "arousal": 0.0, "episodes": {}},
                writer="test")
    fac, gw, box = bench(store, [])
    #: A connect names what it met: a want's id (BRIEF 466 (2): never a turn).
    meets = ""
    if kind == "connect":
        from mind import goals

        gstate = goals.load(store)
        goal = goals.mint(gstate, title="find the green mug he lost", now=box[0])
        goals.save(store, gstate, now=box[0])
        meets = sc().want_id("g", goal["id"])
    gw.replies = [thought(kind, 6, text=text, feeling=feeling, meets=meets)]
    sev(store)
    await fac.run()
    await fac._task
    got = rows(store)
    assert [r["kind"] for r in got] == [kind]
    assert got[0]["origin"] == "subconscious"
    stream = read_state(store, sc().STATE)["stream"]
    assert [e["kind"] for e in stream] == [kind]
    mood = read_state(store, "mind.mood") or {}
    episodes = mood.get("episodes") or {}
    curiosities = [r for r in store.query("state") if str(r["key"]).startswith("curiosity.")]
    readings = il.take_readings(store, box[0])
    folded, _ = il.arm(readings, {}, now=box[0])
    if kind == "feel":
        assert episodes["curious"]["source"] == "subconscious"
        assert episodes["curious"]["intensity"] == pytest.approx(0.2 + 0.04 * 6)
    else:
        assert episodes == {}
    if kind == "wonder":
        assert len(curiosities) == 1
        row = curiosities[0]["json"]
        assert row["origin"] == "subconscious" and row["ephemeral"] is True
        assert row["cites"][0]["table"] == "ledger"
    else:
        assert curiosities == []
    if kind == "mull":
        assert folded["armed"][il.TRIGGER_SUBCONSCIOUS]["thought"] == text
        assert il.TRIGGER_SUBCONSCIOUS in il.live_armed(folded["armed"], now=box[0])
        trigger = il.choose_trigger(readings, folded, now=box[0])
        assert trigger.kind == il.TRIGGER_SUBCONSCIOUS and text in trigger.observation
    else:
        assert il.TRIGGER_SUBCONSCIOUS not in (folded.get("armed") or {})


def test_a_same_tag_feeling_inside_a_live_episode_builds_it(store):
    """BRIEF 628 overturned 457 (5)'s refresh (max, no stacking): a same-tag
    feeling is a raise like any other, rule 31's build
    (`tests/rules/test_628_a_doubled_thought_stacks.py` holds the push)."""
    from brain.mind_loop import route_effects

    now = seeded_now(store)
    write_state(store, "mind.mood", {"episodes": {"curious": {
        "intensity": 0.5, "source": "presence", "at": now - 60}}}, writer="test")
    route_effects.apply_emotion(store, "curious", 0.3, now=now, source="subconscious")
    ep = read_state(store, "mind.mood")["episodes"]["curious"]
    assert ep["intensity"] == pytest.approx(0.5 + 0.3 * 0.5), "it did not build"
    assert ep["at"] == now and ep["source"] == "subconscious"


# ---------------------------------------------------------- the contract


def test_an_invalid_line_is_nothing():
    mod = sc()
    good = thought("notice")
    assert mod.validate(good).kind == "notice"
    for bad in (None, "notice", [], {**good, "kind": "act"}, {**good, "strength": 11},
                {**good, "strength": 2.5}, {**good, "strength": True},
                {**good, "feeling": "smug"}, {k: v for k, v in good.items() if k != "touches"},
                {**good, "thought": ""}, {**good, "thought": 7}):
        assert mod.validate(bad).kind == "nothing", bad
    long = mod.validate({**good, "thought": " ".join(["word"] * 30)})
    assert len(long.thought.split()) == 14
    assert mod.validate({**good, "touches": "made-up"}).touches == ""
    assert mod.validate({**good, "touches": "q1"}, touchable=["q1"]).touches == "q1"


@pytest.mark.asyncio
async def test_an_invalid_reply_files_nothing(store):
    fac, _gw, _box = bench(store, [{"salience": 9, "suggest": "act"}])
    sev(store)
    await fac.run()
    await fac._task
    assert [(r["kind"], r["filed"]) for r in rows(store)] == [("nothing", "missing field")]


def test_the_duplicate_guard_files_a_repeat_as_nothing(store):
    mod = sc()
    now = seeded_now(store)
    ev = [mod.Event(mod.EV_SEV, "ledger", 1, "x", 0.7, now)]
    stream = [{"at": now - 60, "kind": "notice", "thought": "he picked the green mug back up"}]
    repeat = mod.validate(thought("notice", 3, text="picked the green mug up again"))
    assert mod.filed_by_noise(repeat, ev, stream, now=now, only_strangers=False).kind == "nothing"
    #: BRIEF 460 (1): at every strength (457 filed only strength <= 3).
    stronger = mod.validate(thought("notice", 4, text="picked the green mug up again"))
    assert mod.filed_by_noise(stronger, ev, stream, now=now, only_strangers=False).kind == "nothing"
    old = [{**stream[0], "at": now - 601}]
    assert mod.filed_by_noise(repeat, ev, old, now=now, only_strangers=False).kind == "notice"


def test_an_overheard_only_pass_cannot_notice_and_a_stranger_only_one_only_feels(store):
    mod = sc()
    now = seeded_now(store)
    heard = [mod.Event(mod.EV_OVERHEARD, "turns", 1, "overheard", 0.5, now)]
    for kind, kept in (("notice", "nothing"), ("connect", "nothing"), ("wonder", "wonder"),
                       ("feel", "feel"), ("mull", "mull")):
        got = mod.filed_by_noise(mod.validate(thought(kind, 6)), heard, [], now=now,
                                 only_strangers=False)
        assert got.kind == kept, kind
    seen = [mod.Event(mod.EV_SEV, "ledger", 2, "x", 0.7, now)]
    for kind, kept in (("notice", "nothing"), ("wonder", "nothing"), ("feel", "feel")):
        got = mod.filed_by_noise(mod.validate(thought(kind, 6)), seen, [], now=now,
                                 only_strangers=True)
        assert got.kind == kept, kind


@pytest.mark.asyncio
async def test_an_overheard_only_pass_files_its_notice_as_nothing(store):
    fac, _gw, _box = bench(store, [thought("notice", 6)])
    said(store, "did you see the game", source="overheard")
    await fac.run()
    await fac._task
    assert [(r["kind"], r["filed"]) for r in rows(store)] == [("nothing", "overheard")]


# ------------------------------------------------------------ his turn


def test_the_surface_line_renders_at_5_and_not_at_4_or_after_ten_minutes(store):
    from brain.context.assembly import LiveBlockSource
    from brain.context.blocks import render_noticed

    now = seeded_now(store)
    #: BRIEF 720: a lasting thing; a gesture with the mug is a passing moment
    #: about his body, which no longer rides (`blocks._noticed_rides`).
    text = "he picked up a green notebook"
    for strength, age, want in ((5, 0.0, True), (4, 0.0, False), (5, 601.0, False),
                                (9, 599.0, True)):
        write_state(store, "mind.subconscious.surface",
                    {"text": text, "at": now - age,
                     "strength": strength}, writer="test")
        line = render_noticed(LiveBlockSource(store).subconscious_surface(), now=now)
        assert (line == f"Just noticed: {text}") is want, (strength, age)


@pytest.mark.asyncio
async def test_a_pass_writes_the_surface_at_5_and_not_at_4(store):
    fac, _gw, _box = bench(store, [thought("notice", 4, text="a quiet one"),
                                   thought("notice", 5, text="a louder one")])
    sev(store)
    await fac.run()
    await fac._task
    #: BRIEF 463: a 4 rides the fresh list, never the standing line.
    assert "text" not in (read_state(store, "mind.subconscious.surface") or {})
    sev(store, "Ryan stands up")
    await fac.run()
    await fac._task
    assert read_state(store, "mind.subconscious.surface")["text"] == "a louder one"


# ------------------------------------------------------------- the knob


class Scheduler:
    def __init__(self) -> None:
        self.names: list[str] = []
        self.speech_hold = None

    def add_job(self, spec, handler=None, *args, **kwargs) -> None:
        self.names.append(spec.name)

    def mark_ambient(self, name) -> None:
        pass


def test_the_knob_off_makes_no_call_and_changes_no_other_behaviour(store):
    from brain.mind_loop import inner_life as il
    from brain.mind_loop.loop import MindConfig, MindLoop

    mod = sc()
    assert MindConfig().subconscious is False
    assert MindConfig.from_env({}).subconscious is False
    assert MindConfig.from_env({"BRAIN_MIND_SUBCONSCIOUS": "1"}).subconscious is True
    now = seeded_now(store)
    gw = Gateway([])
    off = Mind(store, [now], gw, on=False)
    assert mod.register_jobs(Scheduler(), off) == []
    assert getattr(off, "subconscious", None) is None
    assert mod.health(off) == {"enabled": False, "last_pass_ts": None, "last_error": None,
                               "today": {}, "waiting": 0, "bad_json": 0,
                               #: BRIEF 467 (2)
                               "truncated": 0, "paused": 0, "attention": [],
                               #: BRIEF 468 (4)
                               "bar": {}, "seen": 0, "below_bar": 0}
    assert set(mod.health(off)) == mod.HEALTH_KEYS
    assert gw.calls == []
    #: The inner life reads no subconscious row and arms nothing new.
    readings = il.take_readings(store, now)
    assert readings.subconscious_mull is None
    assert il.arm(readings, {}, now=now)[0].get("armed") == {}
    #: The loop registers exactly what it did without the faculty.
    jobs = {}
    for on in (False, True):
        sched = Scheduler()
        loop = MindLoop(store=store, gateway=None, engine=None,
                        config=MindConfig(enabled=True, subconscious=on),
                        clock=lambda: now)
        loop.attach(sched)
        jobs[on] = sched.names
    assert mod.JOB not in jobs[False]
    assert jobs[True] == [*jobs[False], mod.JOB]


def test_the_health_block_carries_the_five_keys(store):
    mod = sc()
    now = seeded_now(store)
    fac = mod.Subconscious(Mind(store, [now], Gateway([])), onset=Onset(),
                           speaking=lambda: False)
    got = fac.health()
    assert set(got) == mod.HEALTH_KEYS and got["enabled"] is True


def test_the_subconscious_is_outside_the_lived_ground():
    from mind.common import REFLECTIVE_SOURCES

    assert "subconscious" in REFLECTIVE_SOURCES


# ------------------------------------------- the rework: `meets`, the draft


def test_the_schema_requires_six_fields_and_meets_is_one():
    schema = sc().schema()
    #: BRIEF 956 (REWORK): and the cites, right after the thought.
    assert schema["required"] == ["thought", "his_lines", "my_lines", "other_lines", "seen",
                                  "repeat", "earlier_line", "later_line",  # BRIEF 956c
                                  "kind", "strength", "touches", "meets", "feeling"]
    assert schema["properties"]["meets"] == {"type": "string"}


def test_a_connect_must_name_what_it_meets_and_nothing_else_may():
    mod = sc()
    shown = ["t41", "q2"]

    def line(kind, meets):
        return {**thought(kind), "meets": meets}

    #: BRIEF 466 (2): a turn id is never met, even where it was shown.
    got = mod.validate(line("connect", "t41"), meetable=shown)
    assert (got.kind, got.filed) == ("nothing", "meets")
    assert mod.validate(line("connect", "q2"), meetable=shown).meets == "q2"
    assert mod.validate(line("connect", ""), meetable=shown).filed == "meets"
    assert mod.validate(line("connect", "t99"), meetable=shown).kind == "nothing"
    assert mod.validate(line("notice", "q2"), meetable=shown).kind == "nothing"
    assert mod.validate(line("notice", ""), meetable=shown).kind == "notice"
    five = {k: v for k, v in thought("notice").items() if k != "meets"}
    assert mod.validate(five, meetable=shown).kind == "nothing", \
        "a line without the sixth field is incomplete"


@pytest.mark.asyncio
async def test_a_connect_to_his_turn_is_filed_meets(store):
    """BRIEF 466 (2): `meets` admits want ids only (457's own first version
    recorded this connect; 13 of its 15 connects met a turn)."""
    fac, gw, _box = bench(store, [])
    turn = said(store, "I keep forgetting my coffee")
    gw.replies = [thought("connect", 6, text="the coffee he nearly forgot", touches="mug",
                          meets=f"t{turn}")]
    sev(store, "Ryan picks up the coffee mug")
    await fac.run()
    await fac._task
    got = rows(store)
    assert [(r["kind"], r["meets"], r["filed"]) for r in got] == [("nothing", "", "meets")]


@pytest.mark.asyncio
async def test_the_parts_carry_the_drafts_headings(store):
    fac, gw, _box = bench(store, [thought("notice")],
                          frame=lambda: "data:image/jpeg;base64,AAAA")
    turn = said(store, "I keep forgetting my coffee")
    sev(store)
    await fac.run()
    await fac._task
    req = gw.calls[0]
    text = user_text(req)
    for heading in ("## WHAT YOU WANT NOW", "## YOUR DAY SO FAR", "## WHAT JUST CHANGED"):
        assert heading in text, heading
    assert text.index("## WHAT YOU WANT NOW") < text.index("## YOUR DAY SO FAR") \
        < text.index("## WHAT JUST CHANGED")
    fresh = text.split("## WHAT JUST CHANGED", 1)[1]
    #: BRIEF 956: both sides of the talk under one label.
    assert "\nEVENTS\n" in fresh and "\nTHE TALK\n" in fresh and "\nHERE\n" in fresh
    #: BRIEF 956 REWORK: numbered lines, the turn's own words.
    assert turn and "\n1. just now, Ryan (spoken): I keep forgetting my coffee" in fresh
    assert "FRAME: attached" in fresh
    assert "BUILDER NOTE" not in req.messages[0]["content"]
    assert req.messages[0]["content"].startswith("You are Reachy's SUBCONSCIOUS")


def test_the_scenario_fixtures_speak_the_renderers_labels():
    import json
    import pathlib

    mod = sc()
    path = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "subconscious_scenarios.json"
    scenarios = json.loads(path.read_text(encoding="utf-8"))
    assert len(scenarios) == 28
    for s in scenarios:
        labels = {line for line in s["changed"].splitlines()
                  if line and not line.startswith(("-", "[", " ")) and ":" not in line}
        assert labels <= set(mod.FRESH_LABELS), (s["id"], labels)
        assert set(s["expect_kind"]) <= set(mod.KINDS), s["id"]
        if "connect" in s["expect_kind"]:
            meets = s["expect_meets"]
            ids = {w.split("]", 1)[0].lstrip("[") for w in s["wants"]}
            assert meets in ids or f"[{meets}]" in s["changed"], s["id"]


# --------------------------------------- 459's quiet: the door this reads


def quiet_wired(fac, scalar) -> None:
    """The mind loop's door as `app._build_mind` wires it since 459:
    `asleep=lambda: self.gates.rest.quiet`, and the depth beside it."""
    fac.mind.asleep = lambda: scalar.quiet
    fac.mind.rest_depth = lambda: scalar.depth


@pytest.mark.asyncio
async def test_quiet_drops_the_rows_offered_and_starts_no_pass(store):
    from tests.conftest import rest_scalar_at

    fac, gw, _box = bench(store, [thought("notice")])
    scalar = rest_scalar_at(0.3)
    assert scalar.quiet is True and scalar.asleep is False, \
        "the case: quiet (the first heavy blink) and not yet asleep"
    quiet_wired(fac, scalar)
    sev(store, salience=0.9)
    got = await fac.run()
    assert got["waiting"] == 0 and got["started"] is False
    assert fac.health()["waiting"] == 0
    assert gw.calls == []


@pytest.mark.asyncio
async def test_a_stir_does_not_reopen_it_and_a_wake_does(store):
    from tests.conftest import rest_scalar_at

    fac, gw, _box = bench(store, [thought("notice")])
    scalar = rest_scalar_at(0.0)
    scalar.w = 0.149
    scalar.tick(scalar.clock.now())
    quiet_wired(fac, scalar)
    scalar.stir("overheard")
    assert scalar.quiet is True and scalar.depth < 0.3
    sev(store, salience=0.9)
    got = await fac.run()
    assert got["waiting"] == 0 and gw.calls == [], "a stir reopened the subconscious"
    scalar.wake("voice")
    sev(store, "Ryan sits back down", salience=0.9)
    got = await fac.run()
    assert got["started"] is True
    await fac._task
    assert len(gw.calls) == 1


@pytest.mark.asyncio
async def test_the_rest_knob_off_reads_not_quiet(store):
    from brain.turn.gates import MODE_OFF

    from tests.conftest import rest_scalar_at

    fac, gw, _box = bench(store, [thought("notice")])
    scalar = rest_scalar_at(1.0, mode=MODE_OFF)
    assert scalar.quiet is False and scalar.depth == 0.0
    quiet_wired(fac, scalar)
    sev(store)
    got = await fac.run()
    assert got["started"] is True
    await fac._task
    assert len(gw.calls) == 1
