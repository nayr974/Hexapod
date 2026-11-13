"""Brief 388, the body half: a second reply is spoken or refused, never kept.

THE FAULT. `AudioService._on_assistant_delta` returned without `begin_speech`
whenever the current run was neither ended nor cancelled, on the comment "the
gateway serialises replies per session, so the body's job is only to not
attach twice" (25db6d40, 2026-09-15). The gateway does not serialise them: one
duplex socket carries one driven request per reply and ignores a second while
the first is in progress (`gateway_voice/session.py:attach_driven`), and the
body never asked again -- so the second reply existed as text and was never
spoken. gx10-2's read of 2026-11-07: "Sorry. I'll stop." (rf6e237b73e02) was
generated and never heard.

THE FIX, AND WHY IT IS THE BODY THAT WAITS. The gateway's own guard is
contract 10.1 as amended ("one reply at a time" per socket), so asking at once
would be ignored exactly as before; the body holds the run and attaches it at
the first moment the gateway will take it -- `audio.end` (the gateway's
terminal precedes it) or the body's own cancel (whose `tts_cancel` precedes
the request on the same FIFO socket). A run held and then superseded, barged
or aborted is REFUSED with a `speaker_report` row, `end_reason: refused`.
"""

from __future__ import annotations

import re

from body.shell import audio as audiomod

from body import frames
from tests.body.test_shell_audio import FakeSocket, attach_socket, make_service


def delta(run_id: str) -> dict:
    return {"type": "assistant_delta", "run_id": run_id, "text": "Hello"}


def driven(service) -> list[dict]:
    return [f for f in service.voice._ws.text
            if f.get("type") == "tts" and f.get("driven")]


def refused(service) -> list[dict]:
    return [f for f in service.sent if f.get("type") == "speaker_report"
            and f.get("end_reason") == "refused"]


def speaking(service, run_id: str):
    service.handle(delta(run_id))
    service._on_audio_start({"sample_rate": 24000})
    run = service._current_run()
    assert run is not None and run.run_id == run_id
    return run


def test_a_second_run_attaches_after_the_first_ends_and_is_spoken() -> None:
    """The reply that was kept as text is asked for at the first reply's end."""
    service = make_service()
    attach_socket(service, FakeSocket())
    first = speaking(service, "r_first")
    assert len(driven(service)) == 1

    service.handle(delta("r_second"))
    service.handle(delta("r_second"))          # every later delta of it too
    assert service._current_run() is first, "it does not overlap the first"
    assert len(driven(service)) == 1, "and the gateway is not asked yet"
    assert service.snapshot()["second_run"]["pending"] == "r_second"

    service._on_audio_end()                    # the gateway finished sending
    second = service._current_run()
    assert second is not first and second.run_id == "r_second"
    assert len(driven(service)) == 2, "the second reply was asked for"
    assert service.snapshot()["second_run"] == {
        "pending": None, "attached_late": 1, "refused": 0, "refused_by_why": {},
    }
    assert refused(service) == []


def test_a_second_run_attaches_when_the_first_is_cancelled_on_the_gateway() -> None:
    """`audio.cancelled` is the gateway's terminal, sent after its own cancel."""
    service = make_service()
    attach_socket(service, FakeSocket())
    first = speaking(service, "r_first")
    service.handle(delta("r_second"))
    service._on_audio_cancelled()
    assert first.cancelled is True
    assert service._current_run().run_id == "r_second"
    assert len(driven(service)) == 2


def test_the_cancel_frame_goes_before_the_request_it_frees() -> None:
    """The ordering the attach depends on: on the body's own cancel the
    `tts_cancel` is on the socket BEFORE the driven request, so the gateway
    (which reads one frame at a time) has ended the first reply when it reads
    the second ask."""
    service = make_service()
    sock = FakeSocket()
    attach_socket(service, sock)
    speaking(service, "r_first")
    service.handle(delta("r_second"))
    service.handle({"type": "run_state", "run_id": "r_first", "state": "aborted"})
    kinds = [f.get("type") for f in sock.text]
    assert kinds[-2:] == ["tts_cancel", "tts"], kinds
    assert service._current_run().run_id == "r_second"


def test_a_reply_refused_is_a_row_not_silence() -> None:
    """Three ways a held reply is not spoken, and each one is a record."""
    service = make_service()
    attach_socket(service, FakeSocket())
    speaking(service, "r_first")

    service.handle(delta("r_second"))
    service.handle(delta("r_third"))           # the newer one answers him
    rows = refused(service)
    assert [r["run_id"] for r in rows] == ["r_second"]
    assert rows[0]["refused_why"] == "replaced"
    assert rows[0]["samples_out"] == 0 and rows[0]["played_s"] == 0.0

    service.handle({"type": "run_state", "run_id": "r_third", "state": "aborted"})
    assert [r["refused_why"] for r in refused(service)] == ["replaced", "aborted"]
    assert service._current_run().run_id == "r_first", "the speaking reply is untouched"

    service.handle(delta("r_fourth"))
    service._on_barge_in()                     # a barge clears the queue
    assert [r["refused_why"] for r in refused(service)] == [
        "replaced", "aborted", "barge"]
    assert len(driven(service)) == 1, "nothing that was refused was asked for"
    assert service.snapshot()["second_run"]["refused_by_why"] == {
        "replaced": 1, "aborted": 1, "barge": 1}


def test_the_refused_report_is_the_contracts_frame() -> None:
    """`refused` joins the closed `end_reason`, and `refused_why` rides it."""
    assert "refused" in frames.SPEAKER_END_REASONS
    frame = frames.speaker_report(
        run_id="r1", buffered_max=0, buffered_end=0, underruns=0,
        underruns_speech=0, underruns_filler=0, filler_dropped_samples=0,
        cleared_samples=0, clears=0, behind_ms=0.0, device_rate=16000,
        end_reason="refused", refused_why="replaced")
    assert frame["refused_why"] == "replaced"
    plain = frames.speaker_report(
        run_id="r1", buffered_max=0, buffered_end=0, underruns=0,
        underruns_speech=0, underruns_filler=0, filler_dropped_samples=0,
        cleared_samples=0, clears=0, behind_ms=0.0, device_rate=16000,
        end_reason="drained")
    assert "refused_why" not in plain, "absent, not null, on every other report"
    assert set(audiomod.REFUSED_WHYS) == {
        "replaced", "aborted", "barge", "session_reset", "brain_reconnected"}


# ---------------------------------------------------------------------
# The version, in its four places
# ---------------------------------------------------------------------

#: HISTORY (brief 470, body 0.8.18): 388 shipped as 0.8.17 and this test
#: pinned that version in the four places. The four places now move with
#: `tests/body/motion/test_mood_voice.py`; this test keeps them agreeing with
#: each other and keeps 0.8.17's entry in the version history.
BODY_VERSION = "0.8.17"


def test_the_body_version_agrees_in_its_four_places() -> None:
    import pathlib

    import body

    repo = pathlib.Path(__file__).resolve().parents[2]
    pyproject = (repo / "body" / "pyproject.toml").read_text()
    lock = (repo / "uv.lock").read_text()
    smoke = (repo / "tests" / "test_import_smoke.py").read_text()
    found = {
        "body/pyproject.toml": re.search(
            r'^name = "body"\nversion = "([^"]+)"', pyproject, re.M).group(1),
        "uv.lock": re.search(
            r'^name = "body"\nversion = "([^"]+)"', lock, re.M).group(1),
        "body.__version__": body.__version__,
        "tests/test_import_smoke.py": re.search(
            r'"body": "([^"]+)"', smoke).group(1),
    }
    assert len(set(found.values())) == 1, found
    assert body.__doc__ and f"{BODY_VERSION} (brief 388" in body.__doc__
    assert body.__doc__ and f"{BODY_VERSION} (brief 388" in body.__doc__
