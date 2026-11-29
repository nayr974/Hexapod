"""BRIEF 632: a lively exchange lowers the bar for speaking up.

`mind.engagement`: one short-lived level per speaker of his turns, built by
his contentful turns (compounding with tempo and consecutiveness), unmoved by
commands and by a short yes inside his own task, cut by misses, zeroed by
"not now", spent by what the robot volunteers, drained by quiet. The one
social decider reads it as one factor on the bar for speech the robot starts
(`moment.Gate.price`). RIDER 2: the pause after its reply is a full occasion
while the level is raised and nothing of its own was said for that reply, and
a topic turned there is said as a change of subject.
"""

from __future__ import annotations

import pytest
from brain.social import l4, rows
from brain.social import moment as moment_mod
from brain.social import scene as scene_mod
from brain.store import Store
from mind.candidates import Candidate
from mind.common import iso

from mind import agenda, engagement, receptivity
from tests.rules import test_social_initiate as si

WHO = "speaker_1"
T0 = 1_791_000_000.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-632.db") as handle:
        yield handle


def robot(state, text, at, *, volunteered=False, ms=1500):
    #: A reply is his turn's run; a line of its own is a run of its own.
    runs = list(state.get("runs") or ())
    run = f"v{at}" if volunteered or not runs else runs[-1]
    engagement.take_robot_line(state, text=text, at=at, spoken_ms=ms, outcome="spoken",
                               volunteered=volunteered, run_id=run)


def his(state, text, at, families=()):
    return engagement.take_turn(state, who=WHO, text=text, families=families, at=at,
                                run_id=f"h{at}")


def quick_exchanges(state, n, *, t=T0):
    lines = ["I was listening to Miles Davis earlier", "Yes, the trumpet on So What",
             "Coltrane plays on that record too", "And Bill Evans on piano"]
    row = None
    for i in range(n):
        row = his(state, lines[i], t)
        robot(state, "Kind of Blue is a great one.", t + 1.0)
        t += 9.0
    return row, t


# ----------------------------------------------------------------- the moves


def test_three_quick_contentful_exchanges_pass_one_half_and_one_does_not():
    one = engagement.fresh()
    row, _t = quick_exchanges(one, 1)
    assert row["level"] < 0.5
    three = engagement.fresh()
    row, _t = quick_exchanges(three, 3)
    assert row["level"] >= 0.5, row
    #: The first moves it a little, the third a lot (627's momentum).
    deltas = []
    st = engagement.fresh()
    t = T0
    for i in range(3):
        deltas.append(his(st, f"Miles Davis played trumpet number {i}", t)["delta"])
        robot(st, "Yes.", t + 1.0)
        t += 9.0
    assert deltas[0] < deltas[1] < deltas[2]


def test_one_long_monologue_counts_less_than_three_short_quick_exchanges():
    long = engagement.fresh()
    row = his(long, " ".join(["Miles Davis recorded Kind of Blue in 1959 with Coltrane"] * 6),
              T0)
    three = engagement.fresh()
    row3, _t = quick_exchanges(three, 3)
    assert row["level"] < row3["level"]


def test_a_short_yes_inside_his_own_task_moves_nothing_and_after_a_remark_is_a_miss():
    st = engagement.fresh()
    quick_exchanges(st, 2)
    t = T0 + 100
    #: his own task: a command, and the robot's question about it
    his(st, "set a timer", t, families=())
    robot(st, "Five or ten minutes?", t + 1)
    before = engagement.level_of(st, t + 5)
    row = his(st, "Yes. Sure, whatever.", t + 5)
    assert row["move"] == engagement.NEUTRAL and row["delta"] == pytest.approx(0.0, abs=1e-9)
    assert row["level"] == pytest.approx(before, abs=1e-3)
    #: the same words after something the robot volunteered: a miss
    robot(st, "I keep thinking about the kettle.", t + 10, volunteered=True)
    row = his(st, "Yes. Sure, whatever.", t + 14)
    assert row["move"] == engagement.MISS and row["delta"] < 0


def test_two_misses_in_a_row_are_baseline():
    st = engagement.fresh()
    _r, t = quick_exchanges(st, 3)
    robot(st, "Did you see the moon tonight?", t, volunteered=True)
    first = his(st, "mm", t + 4)
    assert first["move"] == engagement.MISS and 0 < first["level"] < first["before"]
    robot(st, "It was very bright.", t + 6, volunteered=True)
    second = his(st, "okay", t + 10)
    assert second["move"] == engagement.MISS and second["level"] == 0.0


def test_an_absent_answer_to_what_it_volunteered_is_a_miss():
    st = engagement.fresh()
    _r, t = quick_exchanges(st, 3)
    robot(st, "Did you see the moon tonight?", t, volunteered=True)
    assert engagement.take_absent(st, t + 5) is None
    row = engagement.take_absent(st, t + 1.5 + engagement.ABSENT_S + 1)
    assert row and row["move"] == engagement.MISS and row["why"] == engagement.WHY_ABSENT


def test_five_commands_in_a_minute_move_nothing():
    st = engagement.fresh()
    t = T0
    for text, fams in (("turn it up", ["roon"]), ("louder", ()), ("what time is it", ()),
                       ("play Miles Davis", ["roon"]), ("pause the music", ["roon"])):
        row = his(st, text, t, families=fams)
        assert row["move"] == engagement.NEUTRAL, (text, row)
        robot(st, "Done.", t + 1)
        t += 12
    assert engagement.level_of(st, t) == 0.0


def test_a_contentful_two_word_answer_counts_and_length_is_never_the_test():
    assert engagement.contentful("Miles Davis.")
    assert not engagement.contentful("Yes. Sure, whatever. " * 5)
    st = engagement.fresh()
    robot(st, "Who should we put on?", T0)
    row = his(st, "Miles Davis.", T0 + 3)
    assert row["move"] == engagement.RISE and row["delta"] > 0


def test_re_engagement_after_ten_quiet_minutes_rebuilds_faster_than_from_cold():
    warm = engagement.fresh()
    _r, t = quick_exchanges(warm, 3)
    later = t + 600
    assert engagement.level_of(warm, later) < 0.15
    warm_row = his(warm, "Back to Miles Davis for a second", later)
    cold = engagement.fresh()
    cold_row = his(cold, "Back to Miles Davis for a second", later)
    assert warm_row["delta"] > cold_row["delta"]


def test_the_robots_own_remark_lowers_it_and_never_raises_it():
    st = engagement.fresh()
    quick_exchanges(st, 3)
    for i in range(4):
        at = T0 + 40 + i
        before = engagement.level_of(st, at)
        row = engagement.take_robot_line(st, text="Something on my mind.", at=at,
                                         spoken_ms=1000, outcome="spoken",
                                         volunteered=True, run_id=f"v{i}")
        assert row["move"] == engagement.SPEND and row["level"] < before
    cold = engagement.fresh()
    cold["current"] = WHO
    row = engagement.take_robot_line(cold, text="Hello there.", at=T0, spoken_ms=1000,
                                     outcome="spoken", volunteered=True, run_id="v")
    assert row["level"] == 0.0


def test_not_now_and_the_mute_zero_it_at_once():
    st = engagement.fresh()
    _r, t = quick_exchanges(st, 3)
    row = his(st, "not now please", t)
    assert row["move"] == engagement.ZERO and row["level"] == 0.0
    st = engagement.fresh()
    _r, t = quick_exchanges(st, 3)
    row = engagement.take_quiet(st, now=t, muted=True)
    assert row["move"] == engagement.ZERO and engagement.level_of(st, t) == 0.0


def test_a_different_speaker_starts_at_baseline():
    st = engagement.fresh()
    _r, t = quick_exchanges(st, 3)
    row = engagement.take_turn(st, who="speaker_2", text="Is that Miles Davis?", families=(),
                               at=t)
    assert row["before"] == 0.0


def test_628_refines_the_move_made_for_its_run():
    st = engagement.fresh()
    robot(st, "Kettle on?", T0)
    row = his(st, "yes", T0 + 3)
    assert row["move"] == engagement.MISS or row["delta"] <= 0.0
    got = engagement.refine(st, run_ids=[f"h{T0 + 3}"], landed="liked", strength=2, now=T0 + 5)
    assert got and got["delta"] > 0


# ----------------------------------------------------------------- the fold


def _turn(store, role, text, *, source, run, speaker=None, spoken_ms=None, outcome=None):
    #: `turns.ts` is the store's own stamp, so the fold reads the store's clock.
    store.append("turns", {"session_id": "reachy", "role": role, "text": text,
                           "source": source, "run_id": run, "speaker": speaker,
                           "spoken_ms": spoken_ms, "speech_outcome": outcome},
                 writer="test.632")


def test_the_live_fold_reads_his_turns_and_writes_a_row_per_move(store):
    import time

    state = engagement.fresh()
    _turn(store, "user", "old", source="voice", run="r0", speaker=WHO)
    assert engagement.fold(store, state, now=time.time(), session="reachy") == []
    for i, text in enumerate(["Miles Davis played trumpet", "Coltrane on sax too",
                              "Bill Evans on piano"]):
        _turn(store, "user", text, source="voice", run=f"r{i + 1}", speaker=WHO)
        _turn(store, "assistant", "Right, a great band.", source=None,
              run=f"r{i + 1}", spoken_ms=10, outcome="spoken")
    now = time.time() + 1.0
    moves = engagement.fold(store, state, now=now, session="reachy")
    assert [m["move"] for m in moves] == ["rise"] * 3
    assert engagement.level_of(state, now) >= 0.5
    written = store.query("ledger", where={"source": "social", "event": engagement.EVENT},
                          order="id asc", limit=10)
    assert len(written) == 3
    assert engagement.load(store)["cursor"] == state["cursor"]


# ----------------------------------------------------------------- the decider


def _price(level, *, obligation=False, rung=4, source="agenda", meta=None):
    import tempfile

    with tempfile.TemporaryDirectory() as d, Store.open(f"{d}/p.db") as s:
        now = [1000.0]
        moment, gate, _task = si.build(s, now=now)
        if level:
            st = engagement.fresh()
            st["current"] = WHO
            st["people"] = {WHO: {"level": level, "at": moment._wall(), "trace": 0.0,
                                  "momentum": 0.0, "last_kind": "rise"}}
            moment.engagement = st
        cand = Candidate(source=source, target="id:Ryan", value=9.0, lowest_rung=rung,
                         obligation=obligation, why="topic", meta=meta or {"origin": "topic"})
        return gate.price(cand, episode="op1", present=["id:Ryan"])


def test_at_full_engagement_the_bar_for_what_it_starts_is_halved():
    cold, full = _price(0.0), _price(1.0)
    assert full["bar_factor"] == pytest.approx(0.5)
    assert full["floor"] == pytest.approx(cold["floor"] * 0.5, rel=1e-3)
    assert full["floor"] == pytest.approx(sum(full["pressures"].values()), abs=1e-3)
    assert full["pressures"][moment_mod.ENGAGEMENT_TERM] < 0


def test_an_obligations_bar_is_unchanged():
    cold, full = _price(0.0, obligation=True), _price(1.0, obligation=True)
    assert full["floor"] == pytest.approx(cold["floor"])
    assert full["bar_factor"] == 1.0


def test_a_wordless_rung_and_an_afterthought_keep_their_bar():
    assert _price(1.0, rung=rows.RUNG_GLANCE)["bar_factor"] == 1.0
    assert _price(1.0, meta={"origin": agenda.AFTERTHOUGHT_ORIGIN})["bar_factor"] == 1.0


def test_his_turns_damper_is_cut_by_one_minus_the_level(monkeypatch):
    monkeypatch.setattr(moment_mod.Gate, "_his_turn_damper", lambda self, now: 20.0)
    cold, full, three = _price(0.0), _price(1.0), _price(0.75)
    assert cold["dampers"] == pytest.approx(20.0)
    #: planning's ruling (a): `1 - level`, gone at full engagement
    assert full["dampers"] == pytest.approx(0.0)
    assert three["dampers"] == pytest.approx(5.0)
    assert three["his_turn_factor"] == pytest.approx(0.25)
    assert _price(1.0, obligation=True)["dampers"] == pytest.approx(20.0)


# ----------------------------------------------------------------- receptivity


def _outcome(store, *, engaged, verdict="positive"):
    from brain.social.bid import outcome_row

    row = outcome_row(ts=iso(T0), act="topic", kind="remark", rung=4, who="id:Ryan",
                      verdict=verdict, level=True, window_s=10.0, posterior="initiated",
                      window_from="speech_end", verdict_by="reply", engaged=engaged)
    store.append("ledger", {"source": "social", "json": row}, writer="test.632")


def test_a_bid_at_raised_engagement_does_not_move_the_quiet_room_posterior(store, monkeypatch):
    held: dict = {}
    monkeypatch.setattr(receptivity, "_counts_for", lambda s, k: held.get(k) or {})
    monkeypatch.setattr(receptivity, "write_counts",
                        lambda s, k, c: held.__setitem__(k, c) or True)
    _outcome(store, engaged=True)
    receptivity.fold(store, now=T0)
    initiated = held["id:Ryan"]["initiated"]
    assert initiated["rows"] == 0 and initiated["wins"] == 0.0
    assert initiated["cells"][receptivity.ENGAGED_CELL]["wins"] == 1.0
    _outcome(store, engaged=False)
    receptivity.fold(store, now=T0)
    assert held["id:Ryan"]["initiated"]["rows"] == 1


def test_the_level_is_absent_from_receptivitys_row(store, monkeypatch):
    held: dict = {}
    monkeypatch.setattr(receptivity, "_counts_for", lambda s, k: held.get(k) or {})
    monkeypatch.setattr(receptivity, "write_counts",
                        lambda s, k, c: held.__setitem__(k, c) or True)
    _outcome(store, engaged=True)
    receptivity.fold(store, now=T0)
    record = held["id:Ryan"]
    assert set(record) <= set(receptivity.KINDS)
    flat = repr(record)
    assert "level" not in flat and "engagement" not in flat and "trace" not in flat


# ----------------------------------------------------------------- rider 2: the lull


def _lull_rig(store, *, level, volunteered_since=False, afterthought_waits=False):
    now = [1000.0]
    moment, _gate, task = si.build(store, now=now, answerer=si._Answerer())
    si.an_agenda_intention(store)
    if afterthought_waits:
        state = agenda.load(store)
        agenda.add(state, agenda.Item(subject="the shop shuts at five", origin="afterthought",
                                      why="addition", event_id="r-x"), now=si.BASE_WALL)
        agenda.save(store, state)
    si.scene_row(store, speaking=False)
    si.an_opening(store, kind=rows.OPENING_PAUSE_AFTER_SPEECH)
    st = engagement.fresh()
    st["current"] = WHO
    st["people"] = {WHO: {"level": level, "at": moment._wall(), "trace": 0.0,
                          "momentum": 0.0, "last_kind": "rise"}}
    st["volunteered_since_turn"] = volunteered_since
    moment.engagement = st
    out = task.tick() or {}
    return [d for d in out.get("decisions") or () if int(d.get("rung") or 0) >= rows.RUNG_WORDS]


def test_the_pause_after_its_reply_is_wordless_in_a_cold_room(store):
    assert _lull_rig(store, level=0.0) == []


def test_at_a_raised_level_the_pause_turns_the_topic_and_says_so(store):
    spoken = _lull_rig(store, level=0.9)
    assert spoken and all(d.get(moment_mod.TOPIC_TURN_KEY) for d in spoken), spoken
    frame = l4.words_frame(subject="water the plants", origin="intention", topic_turn=True)
    assert "change of subject" in frame
    assert "change of subject" not in l4.words_frame(subject="water the plants",
                                                     origin="intention")


def test_an_afterthought_for_that_reply_means_no_turn_of_topic(tmp_path):
    with Store.open(tmp_path / "a.db") as s:
        assert _lull_rig(s, level=0.9, volunteered_since=True) == []
    with Store.open(tmp_path / "b.db") as s:
        assert _lull_rig(s, level=0.9, afterthought_waits=True) == []


def test_the_after_reply_check_is_untouched():
    import inspect

    from brain.turn import afterthought

    assert "engagement" not in inspect.getsource(afterthought)


def test_the_pause_is_counted_from_the_replys_speech_end(monkeypatch):
    task = scene_mod.SceneTask.__new__(scene_mod.SceneTask)
    task._pause_armed = False
    task._his_run = "run-1"
    ended = {"v": 1.0}
    monkeypatch.setattr(scene_mod.SceneTask, "_since_reply_end", lambda self: ended["v"])
    conv = scene_mod.conversation_block(runs_in_flight=0, speaking=False, onset_busy=False,
                                        since_last_turn_end_s=20.0, muted=False)
    scene = {"conversation": conv, "people": [], "ts": iso(T0)}
    #: his turn ended 20 s ago, the reply 1 s ago: not the pause yet
    assert task.pause_openings(scene) == []
    ended["v"] = 6.0
    conv2 = dict(conv, since_last_turn_end_s=25.0)
    got = task.pause_openings(dict(scene, conversation=conv2))
    assert [o["kind"] for o in got] == [rows.OPENING_PAUSE_AFTER_SPEECH]


# ----------------------------------------------------------------- the console


def test_the_console_serves_the_level_by_the_writers_names(store):
    from brain.console import social_views

    assert social_views.ENGAGEMENT_STATE == engagement.STATE
    assert social_views.ENGAGEMENT_EVENT == engagement.EVENT
    state = engagement.fresh()
    quick_exchanges(state, 3)
    engagement.save(store, state)
    store.append("ledger", {"source": "social", "json": {"event": engagement.EVENT,
                                                          "move": "rise", "level": 0.5}},
                 writer="test.632")
    got = social_views.speaking_up(store, now=T0 + 30)
    assert got["engagement"]["level"] > 0.0 and got["engagement"]["last"]["move"] == "rise"
    assert got["engagement"]["bar_factor"] < 1.0
    assert got["engagement_moves"]
