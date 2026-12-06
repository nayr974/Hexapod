"""BRIEF 845: a robot line ends when its AUDIO ends, not at its row's ts + spoken_ms.

personality.md 3.2, the reply window. The engine writes the assistant row at
`_finalize`, when the text ends, and `spoken_ms` is the whole reply's audio;
for a reply whose audio streams while the run is still going, the audio that
played before the row was written was counted twice. Turn 12156 (296's music
reply): written 03:50:48.093 with about 23.8 s of audio, read as ending
03:51:11.9; the Pi drained at 03:50:57.08, 14.8 s earlier. Ages read short,
and the reply window read open past its end.

Every stamp here is derived from the clock the suite runs under (no date
literal): the rows are written through the real `Store.append`, with the
store's own `utcnow` stepped by the test.
"""
from __future__ import annotations

import datetime as dt

import pytest

from brain.social import addressing as addr
from brain.social import question_floor as qf
from brain.store import Store
from brain.store import store as store_mod

EPOCH = "1b76f149"
RUN = "r845a"
#: The shape of the case: 24 s of audio, the row written 9 s before the drain.
AUDIO_S = 24.0
WRITTEN_BEFORE_DRAIN_S = 9.0
GATEWAY_BEFORE_DRAIN_S = 1.9
REMARK = "[EMOTION:happy] Harvest is going in the office now, the whole album."
#: On the remark's own subject, so the floor's subject rule is not what decides.
HIS = "the album in the office, nice"


def iso(t: float) -> str:
    return (dt.datetime.fromtimestamp(t, dt.UTC).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"))


@pytest.fixture
def base() -> float:
    """The row's write time: now, to the millisecond, from the suite's clock."""
    return round(dt.datetime.now(dt.UTC).timestamp(), 3)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-845.db") as handle:
        yield handle


def write(store, monkeypatch, at: float, table: str, value: dict) -> None:
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at))
    store.append(table, value, writer="bench-845")


def seed(store, monkeypatch, base: float, *, speaker: bool = True,
         gateway: bool = True) -> float:
    """His line, the robot's 24 s reply written 9 s before its drain, and the
    audio's two end rows. Returns the drain's epoch."""
    drain = base + WRITTEN_BEFORE_DRAIN_S
    write(store, monkeypatch, base - 20.0, "turns",
          {"session_id": "reachy", "turn_seq": 0, "role": "user", "source": "voice",
           "speaker": "speaker_1", "speaker_epoch": EPOCH, "run_id": RUN,
           "text": "can you put some music on in the office"})
    write(store, monkeypatch, base, "turns",
          {"session_id": "reachy", "turn_seq": 0, "role": "assistant", "run_id": RUN,
           "text": REMARK, "speech_outcome": "spoken", "spoken_ms": int(AUDIO_S * 1000)})
    if gateway:
        write(store, monkeypatch, drain - GATEWAY_BEFORE_DRAIN_S, "ledger",
              {"source": "gateway", "json": {"event": "speech_outcome_set", "run_id": RUN,
                                             "outcome": "spoken", "why": "audio.end"}})
    if speaker:
        write(store, monkeypatch, drain, "ledger",
              {"source": "gateway", "json": {"event": "body.speaker", "run_id": RUN,
                                             "end_reason": "drained"}})
    return drain


def _robots_line(store):
    rows = store.query("turns", where={"session_id": "reachy", "role": "assistant"},
                       order="id desc", limit=1)
    return dict(rows[0])


def _end_of(store, row):
    """845's helper, or the sum the tree before it took."""
    try:
        from brain.social.line_end import line_end
    except ImportError:  # the tree before 845
        return qf._age(row, 0.0) * -1.0, "row"
    return line_end(store, row)


def test_a_24_s_reply_written_9_s_before_its_audio_ended_ends_at_the_drain(
        store, monkeypatch, base):
    drain = seed(store, monkeypatch, base)
    end, source = _end_of(store, _robots_line(store))
    assert end == pytest.approx(drain, abs=0.002), (end - drain, source)
    assert source == "speaker"


def test_with_no_drain_report_the_gateways_end_stands(store, monkeypatch, base):
    drain = seed(store, monkeypatch, base, speaker=False)
    end, source = _end_of(store, _robots_line(store))
    assert end == pytest.approx(drain - GATEWAY_BEFORE_DRAIN_S, abs=0.002)
    assert source == "gateway"


def test_his_line_past_the_window_from_the_drain_is_outside_it(store, monkeypatch, base):
    """The window from the line's END (296's measured edge): his line 10 s
    past it, counted from the drain, is outside -- where the row's sum
    (`ts + spoken_ms`, 15 s past the drain) read it 5 s inside, `spoke`."""
    drain = seed(store, monkeypatch, base)
    wall = drain + addr.REPLY_WINDOW_S + 10.0
    ok, why, _ = qf.read(store, session_id="reachy", text=HIS, speaker="speaker_1",
                         speaker_epoch=EPOCH, n_present=1, wall=wall)
    assert (ok, why) == (False, qf.WHY_WINDOW)


def test_his_line_inside_the_window_is_still_his_answer(store, monkeypatch, base):
    """The control: 10 s after the drain he is answering it."""
    drain = seed(store, monkeypatch, base)
    ok, why, _ = qf.read(store, session_id="reachy", text=HIS, speaker="speaker_1",
                         speaker_epoch=EPOCH, n_present=1, wall=drain + 10.0)
    assert (ok, why) == (True, qf.WHY_SPOKE)


def test_a_line_no_audio_record_names_keeps_the_rows_own_figure(store, monkeypatch, base):
    """Rows written before either audio row existed: `ts + spoken_ms` is
    the one figure left, and the helper says that is what it returned."""
    seed(store, monkeypatch, base, speaker=False, gateway=False)
    end, source = _end_of(store, _robots_line(store))
    assert end == pytest.approx(base + AUDIO_S, abs=0.002)
    assert source == "row"
