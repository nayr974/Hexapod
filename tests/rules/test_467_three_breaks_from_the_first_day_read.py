"""BRIEF 467: three breaks from the first-day read (462 part A).

1. A WORDLESS OCCASION HAS ITS OWN CANDIDATES. All five `pause_after_speech`
   openings of 462's hour decided nothing: `bid.rung_for` returned None for the
   kind and no queued candidate was a glance or an emotion. At a pause and at
   an ambient gate the gate is now offered a glance toward who spoke (rung 0)
   and one low emotion drawn from the mood (rung 1), through its ordinary
   welcome and refusal, with no queue item.
2. THE THOUGHT IS NOT CUT. The subconscious's token cap is derived from the
   schema's longest valid line plus a margin; a reply cut by the cap is
   counted `truncated` beside `bad_json`; a pass cancelled by his speech is
   counted `paused` and its events are carried into the next pass.
3. THE REST BEAT NAMES ITS CAUSE (the last wake's, or `decay`), and the day's
   asleep declines are kept in the store by robot-day, so a restart does not
   zero them.

Every instant is derived from a row this file seeds; no date literal. Every
store is a real `Store` under tmp_path; the Tier B client is faked.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from typing import Any

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store

from .test_455_two_more_openings_and_the_quiet_edge import WHO, _gated_task, _initiate
from .test_457_the_subconscious_notices import (
    Gateway,
    Onset,
    bench,
    said,
    sc,
    sev,
    user_text,
)
from .test_457_the_subconscious_notices import rows as thought_rows
from .test_457_the_subconscious_notices import seeded_now as seeded_now_457


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-467.db") as handle:
        yield handle


# ------------------------------------- (1) a wordless occasion's own candidates


def _spy(gate) -> list[Any]:
    seen: list[Any] = []
    real = gate.decide

    def spy(candidate, **kw):
        seen.append(candidate)
        return real(candidate, **kw)

    gate.decide = spy
    return seen


@pytest.mark.parametrize("kind", [rows.OPENING_PAUSE_AFTER_SPEECH,
                                  rows.OPENING_AMBIENT_GATE])
def test_a_wordless_opening_with_a_named_speaker_offers_a_glance_the_gate_may_take(
        store, kind):
    """WHAT REDS THIS (pre-467): the gate was offered only the queue's glance
    and emotion rungs, and the queue at a wordless occasion held none -- 462's
    five pauses drained 20 and decided 0."""
    _moment, gate, task = _gated_task(store)
    task._drain = lambda scene: []
    seen = _spy(gate)
    decisions = _initiate(task, kind)
    glances = [c for c in seen if c.lowest_rung == rows.RUNG_GLANCE]
    emotions = [c for c in seen if c.lowest_rung == rows.RUNG_EMOTION]
    assert [c.target for c in glances] == [WHO], seen
    assert len(emotions) == 1, seen
    assert {c.source for c in seen} == {moment_mod.WORDLESS_SOURCE}
    acted = [d for d in decisions if d.get("act")]
    assert any(d["rung"] == rows.RUNG_GLANCE and d["who"] == WHO for d in acted), decisions
    #: the gate decided them: the occasion row counts what it decided
    occasion = [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                               order="id")
                if r["json"].get("event") == rows.INITIATE
                and r["json"].get("kind") == rows.INITIATE_KIND_OCCASION]
    assert occasion and occasion[-1]["decided"] == 2


def test_rung_for_names_both_wordless_kinds():
    for kind in (rows.OPENING_PAUSE_AFTER_SPEECH, rows.OPENING_AMBIENT_GATE):
        assert bid_mod.rung_for(kind=kind, episode_s=None, policy_kind=None) \
            == rows.RUNG_GLANCE, kind
        assert bid_mod.rung_for(kind=kind, episode_s=None, policy_kind="follow") is None


def test_a_full_occasion_gets_no_wordless_candidates(store):
    _moment, gate, task = _gated_task(store)
    task._drain = lambda scene: []
    seen = _spy(gate)
    _initiate(task, rows.OPENING_ATTENTIVE)
    assert [c for c in seen if c.source == moment_mod.WORDLESS_SOURCE] == []


def test_a_pause_with_nobody_named_offers_the_emotion_only(store):
    _moment, gate, task = _gated_task(store)
    task._drain = lambda scene: []
    seen = _spy(gate)
    task._initiate(scene={"people": []}, present=[], speaking=False, answered=set(),
                   openings=[(7, {"event": rows.OPENING,
                                  "kind": rows.OPENING_PAUSE_AFTER_SPEECH, "who": None})])
    assert [c.lowest_rung for c in seen] == [rows.RUNG_EMOTION]


def test_the_emotion_is_drawn_from_the_mood_and_reaches_the_frame(store):
    from mind.common import write_state

    from .test_452_the_room_gets_a_wordless_answer import _Hub, _Relay

    write_state(store, "mind.mood", {"suggested_emotion": "", "lean": ["happy"]},
                writer="test")
    assert moment_mod.mood_emotion(store) == "happy"
    write_state(store, "mind.mood", {"suggested_emotion": "affectionate",
                                     "lean": ["happy"]}, writer="test")
    assert moment_mod.mood_emotion(store) == "affectionate"
    #: the forbidden startle and an unreadable mood fall back to rung 1's tag
    write_state(store, "mind.mood", {"suggested_emotion": rows.RUNG3_FORBIDDEN_TAG,
                                     "lean": []}, writer="test")
    assert moment_mod.mood_emotion(store) == bid_mod.RUNG1_TAG
    cands = moment_mod.wordless_candidates(
        {"kind": rows.OPENING_PAUSE_AFTER_SPEECH, "who": WHO}, emotion="happy")
    emotion = [c for c in cands if c.lowest_rung == rows.RUNG_EMOTION][0]
    assert emotion.meta["emotion"] == "happy"
    #: a low emotion: rung 1's intensity, the mood's tag
    now = seeded_now_457(store)
    m = moment_mod.Moment(store, relay=_Relay(), clock=lambda: now, wall=lambda: now)
    hub = _Hub()
    ans = bid_mod.Answerer(store, m, hub=hub, relay=_Relay(), session_id="reachy",
                           clock=lambda: now, wall=lambda: now)
    row = ans.initiate(rung=rows.RUNG_EMOTION, who=None, why="pause_after_speech",
                       emotion="happy")
    assert row is not None and row["delivered"] is True
    frame = [f for f in hub.frames if f.get("type") == "emotion"][-1]
    assert (frame["tag"], frame["intensity"]) == ("happy", bid_mod.RUNG1_INTENSITY)


def test_a_refused_wordless_candidate_is_never_held(store):
    from mind.candidates import Candidate

    moment, _gate, task = _gated_task(store)
    cand = Candidate(source=moment_mod.WORDLESS_SOURCE, target=WHO, value=1.0,
                     lowest_rung=rows.RUNG_GLANCE, why="pause_after_speech")
    task._gate.decide = lambda candidate, **kw: {"act": False, "why": "cost",
                                                 "penalty": 3.0}
    assert task._decide(cand, episode="op1", present=[WHO], opening=None,
                        speaking=False) is None
    assert task.held == 0 and moment.flush_held() == []


# ------------------------------------------------------- (2) the thought is not cut


def test_the_schemas_longest_line_fits_under_the_cap():
    """WHAT REDS THIS (pre-467): `MAX_TOKENS = 60`, typed, and 462's third
    post-wake call was cut there (`finish_reason: length`, 60 tokens)."""
    mod = sc()
    line = mod.longest_line()
    obj = json.loads(line)
    #: BRIEF 956: and the two cite fields, each at its bound.
    assert set(obj) == set(mod.FIELDS) | set(mod.CITE_FIELDS) | set(mod.CLAIM_FIELDS)
    assert len(obj["thought"].split()) == mod.THOUGHT_WORDS
    assert mod.validate(obj, touchable=[obj["touches"]], meetable=[obj["meets"]]).valid
    assert mod.MAX_TOKENS == mod.token_cap()
    assert mod.MAX_TOKENS >= mod.line_tokens(line) + mod.TOKEN_MARGIN
    assert mod.MAX_TOKENS > 60, "462's cut was at 60"


@pytest.mark.asyncio
async def test_a_reply_cut_at_the_cap_is_counted_truncated_beside_bad_json(store):
    from brain.gateway import BadJson

    class Cut(Gateway):
        async def complete_json(self, req):
            self.calls.append(req)
            raise BadJson("tier b: reply is not JSON (Unterminated string)",
                          raw='{"thought": "he is', finish_reason="length")

    fac, _gw, _box = bench(store, [])
    fac.mind.gateway = Cut([])
    sev(store, "Ryan yawns wide")
    await fac.run()
    await fac._task
    got = fac.health()
    assert (got["truncated"], got["bad_json"]) == (1, 0)
    assert set(got) == sc().HEALTH_KEYS
    assert sc().health(None)["truncated"] == 0
    assert thought_rows(store) == []


class _Arriving(Gateway):
    """457's fake Tier B client, and an event set the moment a call reaches it
    (BRIEF 813): the call is then provably out, its onset baseline read."""

    def __init__(self, replies: list[Any], gate: asyncio.Event | None = None) -> None:
        super().__init__(replies, gate)
        self.arrived = asyncio.Event()

    async def complete_json(self, req: Any) -> Any:
        self.arrived.set()
        return await super().complete_json(req)


@pytest.mark.asyncio
async def test_a_pass_cancelled_by_his_speech_is_paused_and_its_event_is_in_the_next(
        store, monkeypatch):
    """WHAT REDS THIS (pre-467): the cancelled pass's events went back into the
    wait and the next pass took the five most salient, so his turns crowded
    out the change that started the cancelled one.

    BRIEF 813: every wait is on the thing it means. The onset moves only once
    the call has reached the gateway (a 10 ms sleep decided it, and under the
    12-shard load the onset could move before the pass read its baseline, so
    the call ran to its deadline and the 2 s `wait_for` timed out). The pass
    is then awaited with no deadline of the test's own, and the pass's own
    3 s budget is lifted so the box's load cannot end the call before the
    onset watch does: the pass ends because his speech closed it."""
    mod = sc()
    monkeypatch.setattr(mod, "DEADLINE_S", 600.0)
    onset = Onset()
    gate = asyncio.Event()
    fac, _gw, _box = bench(store, [], onset=onset)
    gw = _Arriving([], gate)
    fac.mind.gateway = gw
    first = sev(store, "Ryan sets a parcel on the desk", salience=0.6)
    got = await fac.run()
    assert got["started"] is True
    arrived = asyncio.ensure_future(gw.arrived.wait())
    await asyncio.wait({arrived, fac._task}, return_when=asyncio.FIRST_COMPLETED)
    assert arrived.done() and not fac._task.done(), "the pass ended before its call"
    onset.busy, onset.seq = True, onset.seq + 1
    await fac._task
    assert fac.health()["last_error"] == mod.ABORTED, fac.health()
    assert fac.health()["paused"] == 1
    #: while he speaks, six of his turns arrive, each more salient
    for i in range(6):
        said(store, f"and another thing number {i}")
    await fac.run()
    onset.busy = False
    gw.gate = None
    got = await fac.run()
    assert got["started"] is True
    await fac._task
    events = user_text(gw.calls[1]).split("EVENTS\n", 1)[1].split("\nROOM", 1)[0]
    assert "parcel on the desk" in events, events
    cited = {(c["table"], c["id"]) for c in thought_rows(store)[0]["cites"]}
    assert ("ledger", first) in cited


# ------------------------------------------------------- (3) rest and its counts


def _scalar(clock, **knobs):
    from brain.turn.gates import MODE_ENFORCE, GateConfig, RestScalar

    knobs.setdefault("rest_mode", MODE_ENFORCE)
    from tests.golden.test_gates_rest import never_quiet

    return RestScalar(dataclasses.replace(GateConfig(), **knobs), clock,
                      localtime=never_quiet)


def _beat(store, now: float) -> str | None:
    from mind import residents

    out = residents.rest_beats(store, now)
    if out.get("beat") is None:
        return None
    row = store.query("ledger", where={"source": "memory"}, order="id desc", limit=1)[0]
    return str(row["json"]["moment"])


def _decay_to_rest(scalar, clock) -> None:
    for _ in range(400):
        clock.advance(60.0)
        scalar.tick()
        if scalar.resting:
            return
    raise AssertionError("never came to rest")


def test_a_beat_after_a_decay_is_labelled_decay_and_a_wake_by_its_cause(store):
    """WHAT REDS THIS (pre-467): the beat read `state.rest.reason`, which is
    `last_reset_reason` -- "boot" from every restart until a wake, so 462's
    four beats all read "(boot)", the 19:32 stir among them."""
    from brain.turn import ManualClock

    from mind import residents

    now = seeded_now_457(store)
    clock = ManualClock(1_000.0)
    rest = _scalar(clock)
    rest.save(store)
    assert _beat(store, now) is None  # first sight
    _decay_to_rest(rest, clock)
    rest.save(store)
    assert _beat(store, now + 1) == f"{residents.DOZE_TEXT} (decay)"
    #: a restart mid-nap, then his voice stirs it up out of resting
    again = _scalar(clock)
    again.load(store)
    for _ in range(10):
        again.stir("rest:stir")
        if not again.resting:
            break
    again.save(store)
    assert _beat(store, now + 2) == f"{residents.WAKE_TEXT} (rest:stir)"
    _decay_to_rest(again, clock)
    again.save(store)
    assert _beat(store, now + 3) == f"{residents.DOZE_TEXT} (decay)"
    again.wake("name")
    again.save(store)
    assert _beat(store, now + 4) == f"{residents.WAKE_TEXT} (name)"


def _task_at(store, wall: float):
    moment = moment_mod.Moment(store, clock=lambda: 1000.0, wall=lambda: wall)
    return moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)


def test_a_restart_keeps_the_days_asleep_declines_and_the_open_run(store):
    """WHAT REDS THIS (pre-467): the tally lived in the process; 462's 19:24
    restart dropped 73 minutes of asleep declines and the next row's
    `declined_since_last` was null."""
    from mind.common import DEFAULT_TZ
    from mind.daynotes import note_day_bounds
    from mind.reach_out import robot_day

    #: mid-robot-day of the seeded row's day, so the +5 s restart cannot step
    #: across 04:00 (813's land: the edge arm walked it over the day line)
    seeded = seeded_now_457(store)
    wall = note_day_bounds(robot_day(seeded, DEFAULT_TZ))[0] + 8 * 3600.0
    task = _task_at(store, wall)
    for _ in range(7):
        task._note_decline(rows.DECLINE_ASLEEP)
    assert task.describe()["declined_today"] == {
        "day": robot_day(wall, DEFAULT_TZ), rows.DECLINE_ASLEEP: 7}
    #: the restart
    again = _task_at(store, wall + 5.0)
    assert again.describe()["declined_today"][rows.DECLINE_ASLEEP] == 7
    again._note_decline(rows.DECLINE_ASLEEP)
    assert again.describe()["declined_today"][rows.DECLINE_ASLEEP] == 8
    #: the run the dead process never reported continues, and is reported on
    #: the next row whole
    again._note_decline(rows.DECLINE_QUIET)
    row = [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                          order="id")
           if r["json"].get("event") == rows.INITIATE][-1]
    assert row["why"] == rows.DECLINE_QUIET
    assert row["declined_since_last"][rows.DECLINE_ASLEEP] == 8
    #: a new robot-day starts at zero
    tomorrow = _task_at(store, wall + 86400.0)
    assert tomorrow.describe()["declined_today"] == {
        "day": robot_day(wall + 86400.0, DEFAULT_TZ)}


def test_health_writes_is_unchanged_by_467():
    from brain import row_keys

    for key in ("declined_today", "truncated", "paused"):
        assert key not in row_keys.HEALTH_WRITES
    assert {"social", "subconscious"} <= set(row_keys.HEALTH_WRITES)
