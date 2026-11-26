"""BRIEF 653: faculties that read or write nothing.

(1) Expectation never saw music start: `predict.last_music_at` read a
top-level `at`/`ts` on `state.mind.music`, which the scrobbler never writes
(its keys are `day`, `last`, `last_check`, `last_skip`, `recent`). A start of
play is a scrobble: `last.at` and each `recent[].at`; `last_check.at` is a
reading of the zone and never a start.

(3) Becoming said there was no interests engine while the engine ran. Its A2
exemption (a stale opinion sharing a word with a strong interest is kept) did
run, but read the engine's row as if nobody wrote it: a FADED entry and an
undecayed charge both counted as strong.

(2) The body's beats were recorded `admitted: false` and reached nothing.
The mind loop's soma tick now admits them as moments (decision 257), held
over while muted or at rest, at the end of this file.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import epoch, iso, read_state, write_state
from mind.vitals import Reading

from mind import becoming, interests, music, predict, soma

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def play(store, title, at):
    """A start of play, written by THE SCROBBLER ITSELF, not a hand dict."""
    out = music.scrobble(store, {"state": "playing", "title": title, "artist": "Foy Vance",
                                 "zone": "Office"}, at, tz="America/Vancouver")
    assert out["logged"] is True
    return epoch(out["row"]["at"])


def check(store, at):
    """A later reading of a stopped zone: a check, never a start."""
    out = music.scrobble(store, {"state": "stopped", "zone": "Office"}, at,
                         tz="America/Vancouver")
    assert out["logged"] is False


# ------------------------------------------------------------ (1) music


def test_a_seeded_play_is_seen_and_not_the_last_check(store):
    started = play(store, "Upbeat Feelgood", NOW - 600)
    check(store, NOW - 60)
    #: The row carries no top-level `at`/`ts`: that is what the old read used.
    row = read_state(store, music.MUSIC_STATE)
    assert "at" not in row and "ts" not in row
    assert predict.last_music_at(store) == started
    #: and the rhythm's `music_recent` follows from it
    assert predict._observed(store, NOW).music_recent is True


def test_a_forecast_of_music_start_is_scored(store):
    started = play(store, "Upbeat Feelgood", NOW - 600)
    t0, t1 = started - 300, started + 600
    state = {"open": [{"id": "f0", "ts": t0, "t0": t0, "t1": t1, "cell": "wkdy:12",
                       "p": {"music_start": 0.7, "quiet": 0.2},
                       "null": {"music_start": 0.1, "quiet": 0.8},
                       "observable": list(predict.EVENTS)}]}
    write_state(store, predict.STATE, state, writer="test")
    out = predict.score_due(store, t1)
    assert out["scored"] == 1
    entry = read_state(store, predict.STATE)["history"][0]
    assert entry["occurred"] == ["music_start"]
    assert entry["llm"] == predict.brier({"music_start": 0.7, "quiet": 0.2}, {"music_start"})
    assert entry["null"] == predict.brier({"music_start": 0.1, "quiet": 0.8}, {"music_start"})
    assert entry["llm"] < entry["null"], "the forecaster that said music is credited"


def test_a_later_track_does_not_hide_a_start_in_the_window(store):
    """Scored after the horizon: a second track since then is `last`, and the
    window's own start is still in `recent`."""
    first = play(store, "Upbeat Feelgood", NOW - 1800)
    later = play(store, "Closed Hand Full of Friends", NOW - 60)
    occurred, observable = predict.truth(store, first - 60, first + 60)
    assert "music_start" in observable and "music_start" in occurred
    assert predict.last_music_at(store) == later


def test_no_scrobble_leaves_music_start_unobservable(store):
    check(store, NOW - 60)  # a check alone is not a start
    assert predict.last_music_at(store) is None
    assert "music_start" not in predict.truth(store, NOW - 900, NOW)[1]


# ---------------------------------------------------------- (3) interests


def seed_interest(store, topic, charge, *, status, last):
    state = interests.empty_state()
    state[interests.ITEMS_MEMBER] = [{"topic": topic, "charge": charge, "status": status,
                                      "last": iso(last), "evidence": []}]
    write_state(store, interests.STATE, state, writer="test")


def stale_opinion(store):
    """An opinion last seen 200 days before the night it is judged on; the
    night is derived from the row seeded."""
    seen = _dt.date(2026, 3, 1)
    state = {"opinions": {}, "archived": []}
    becoming.opinion_add(state, "kettle descaling", kind="opinion", subject="ryan",
                         stance=0.2, date=seen.isoformat())
    write_state(store, becoming.OPINIONS_STATE, state, writer="test")
    night = _dt.date.fromisoformat(state["opinions"]["kettle descaling"]["last_seen"]) \
        + _dt.timedelta(days=200)
    return night, becoming.ref_epoch(night, tz="America/Vancouver")


def test_an_active_strong_interest_keeps_a_stale_opinion(store):
    night, now = stale_opinion(store)
    seed_interest(store, "the kettle", 0.9, status=interests.ACTIVE, last=now - 3600)
    out = becoming.nightly_opinions(store, None, night, tz="America/Vancouver")
    assert out["archived"] == []


def test_a_faded_interest_is_no_reprieve(store):
    night, now = stale_opinion(store)
    seed_interest(store, "the kettle", 0.9, status=interests.FADED, last=now - 3600)
    out = becoming.nightly_opinions(store, None, night, tz="America/Vancouver")
    assert out["archived"] == ["kettle descaling"]


def test_a_charge_decayed_below_strong_is_no_reprieve(store):
    """Core half-life 56 d: 0.6 stamped 60 days ago is about 0.29 tonight."""
    night, now = stale_opinion(store)
    seed_interest(store, "the kettle", 0.6, status=interests.ACTIVE, last=now - 60 * 86400)
    assert abs(interests.decayed_charge({"charge": 0.6, "last": iso(now - 60 * 86400)},
                                        now)) < becoming.OPINION_STRONG_INTEREST
    out = becoming.nightly_opinions(store, None, night, tz="America/Vancouver")
    assert out["archived"] == ["kettle descaling"]


def test_the_gap_no_longer_denies_the_engine(store):
    night, _now = stale_opinion(store)
    out = becoming.nightly_opinions(store, None, night, tz="America/Vancouver")
    assert "interests engine" not in out["gap"]
    assert "USER.md" in out["gap"]
    src = open(becoming.__file__, encoding="utf-8").read()
    assert "no interests engine" not in src


# ------------------------------------------------------------ (2) soma beats
#
# Decision 257 ("yes it can talk to it about its own body"): the mind loop's
# soma tick admits its beats. An admitted beat is a moment, which `mind_say`
# is shown as "what happened today", whose one agenda offer the one decider
# raises. Mute and rest hold a beat over (parked as quiet hours park it) and
# it is drained once when the hold lifts: felt once, never repeated.

def _noon_of_a_seeded_row(store):
    """Local noon of the day the store stamps a row on (no date literal)."""
    store.append("turns", {"session_id": "reachy", "turn_seq": 1, "role": "user",
                           "source": "voice", "text": "morning"}, writer="test.653")
    stamped = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    day = _dt.datetime.fromtimestamp(stamped, TZ)
    return day.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


@pytest.fixture()
def disk_full(monkeypatch):
    """The disk vital degraded and every other reader steady, read by the
    production `read_inputs` (only the readers are stood in for)."""
    full = Reading("bad", "the disk is nearly full (3 GB left)", 3.0)
    monkeypatch.setattr(soma, "read_disk", lambda: full)
    monkeypatch.setattr(soma, "read_memory", lambda: Reading("ok"))
    monkeypatch.setattr(soma, "_default_probe", lambda: Reading("ok"))


def _loop(store, clock, **doors):
    from brain.mind_loop.loop import MindConfig, MindLoop

    return MindLoop(store=store, gateway=None, config=MindConfig(enabled=True, tz=str(TZ)),
                    clock=lambda: clock[0], **doors)


def soma_moments(store):
    return [r for r in store.query("ledger", where={"source": "memory"}, order="id asc",
                                   limit=500)
            if (r.get("json") or {}).get("event") == "mark_moment"
            and (r["json"] or {}).get("source") == soma.MOMENT_SOURCE]


def beat_rows(store):
    return [r["json"] for r in store.query("ledger", where={"source": soma.LEDGER_SOURCE},
                                           order="id asc", limit=500)
            if (r.get("json") or {}).get("event") == "beat"]


async def _ticks(loop, clock, n):
    for _ in range(n):
        await loop.tick_soma()
        clock[0] += 600.0


@pytest.mark.asyncio
async def test_a_degraded_vitals_beat_is_admitted_as_a_moment_and_offered_to_mind_say(
        store, disk_full):
    from tests.rules import test_364_what_it_wants_to_say_is_deliberated as t364

    clock = [_noon_of_a_seeded_row(store)]
    loop = _loop(store, clock)
    await _ticks(loop, clock, soma.BAD_TICKS + 3)

    beats = [b for b in beat_rows(store) if b["vital"] == "disk"]
    assert [b["kind"] for b in beats] == ["degraded"], "felt once, no repeat"
    assert beats[0]["admitted"] is True
    moments = soma_moments(store)
    assert len(moments) == 1 and moments[0]["id"] == beats[0]["moment_id"]
    assert moments[0]["json"]["moment"] == beats[0]["text"]

    #: ITS CONSUMER: `mind_say` is shown it, cites it, and files ONE agenda item.
    now = clock[0]
    t364.seed_room(store, now)
    task, sent = t364.build(store, now, t364.one(want="tell him the disk is full"))
    out = await task.tick()
    assert out["outcome"] == "item", out
    assert f"m1: {beats[0]['text']}" in sent[0]["messages"][1]["content"]
    assert t364.say_rows(store)[0]["sources"] == [
        {"id": "m1", "kind": "moment", "key": f"ledger:m{moments[0]['id']}"}]
    assert [i["origin"] for i in t364.items(store)] == ["deliberation"]


@pytest.mark.asyncio
@pytest.mark.parametrize("hold", ["muted", "asleep", "resting"])
async def test_a_beat_is_held_while_muted_or_at_rest_and_felt_once_after(
        store, disk_full, hold):
    clock = [_noon_of_a_seeded_row(store)]
    holding = [True]
    doors = {}
    if hold == "asleep":
        doors["asleep"] = lambda: holding[0]
    elif hold == "resting":
        doors["rest_row"] = lambda: ({"resting": True, "ts": clock[0]} if holding[0]
                                     else {"resting": False, "ts": clock[0]})
    loop = _loop(store, clock, **doors)

    def set_mute():
        if hold == "muted":
            store.set("state", "mute", {"json": holding[0]}, writer="test.653")

    for _ in range(soma.BAD_TICKS + 2):
        set_mute()
        await loop.tick_soma()
        clock[0] += 600.0
    assert soma_moments(store) == [], f"a beat while {hold} is held over"
    assert [b for b in beat_rows(store) if b["vital"] == "disk"] == []
    assert read_state(store, soma.STATE)["vitals"]["disk"]["pending"]["kind"] == "degraded"

    holding[0] = False
    for _ in range(3):
        set_mute()
        await loop.tick_soma()
        clock[0] += 600.0
    assert len(soma_moments(store)) == 1, "drained once when the hold lifts"
    assert [b["kind"] for b in beat_rows(store) if b["vital"] == "disk"] == ["degraded"]
