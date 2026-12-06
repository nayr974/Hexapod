"""Brief 840: the head moves while it speaks, ON the pose a mood holds.

Ryan: "the robot's head no longer seems to move when it's talking, probably
since we did the mood poses". The rows said otherwise: the Pi's 5 s
`vector-motion` line read `wobble_amp=0.000` through every reply on
2026-12-06, because `MovementManager.set_amplitude_source` had no caller in
the body package since the lift (task 38 D.1, 2026-09-14). And the wobble,
fed, was a weighted PULL toward a sinusoid about 0, so a held pose was dragged
toward neutral while it spoke. Body 0.8.33 feeds it from the speaker
(`SpeakerBuffer.speech_level`, wired in `BodyShell`) and makes it an OFFSET:
the mood or emotion sets the base, speech moves the head about it, and the
base returns after the last clause.

Each test drives the real path: speech PCM written to a real `SpeakerBuffer`,
pulled block by block as PortAudio would, the level read by a real
`MovementManager` on its own injected clock, the pose read as SENT (after the
send limiter). The speech's movement is measured against a TWIN manager given
the same pose and the same clock and no speech, so "about the pose" is a
difference of two runs, not a guess at the base. Every test here was run
against main (body 0.8.32) and failed there; the new attribute is read with
`getattr` and a default so that run fails on behaviour, not on an import.
"""

from __future__ import annotations

import array
import logging
import math

import pytest
from body.motion import voices as voicesmod
from body.motion.channels import CH_HEAD_TZ
from body.motion.manager import MovementManager
from body.shell import audio as audiomod
from body.shell import config as configmod
from body.shell.app import BodyShell

DT = 1.0 / 47.0
RATE = 16000
BLOCK = 512


class Robot:
    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        pass


def speech_pcm(seconds: float, level: float = 0.15) -> bytes:
    """A 220 Hz tone at `level` of full scale: RMS 0.106, a speech level ~0.32."""
    n = int(RATE * seconds)
    return array.array(
        "h", (int(level * 32767 * math.sin(2 * math.pi * 220 * i / RATE)) for i in range(n))
    ).tobytes()


def speech_level(buf) -> float:
    return getattr(buf, "speech_level", 0.0)


def hold(mgr: MovementManager, holder: str | None) -> None:
    """Put a pose under the head. Called every tick (a sustain is a re-set)."""
    if holder == "emotion":
        mgr.queue_emotion_set("thinking", 1.0)


def drive(holder: str | None, *, speak: bool, monkeypatch) -> list[tuple[float, float]]:
    """3 s of the pose alone, 2 s of speech (or not), 4 s after.

    Returns the sent (roll rad, tz m) per tick."""
    if holder == "mood":
        monkeypatch.setattr(voicesmod, "HOLD_MOOD_POSTURE", True)
    mgr = MovementManager(current_robot=Robot())
    buf = audiomod.SpeakerBuffer(RATE, prefill_ms=0.0)
    mgr.set_amplitude_source(lambda: speech_level(buf))
    if holder == "mood":
        mgr.set_mood("happy", 0.8, valence=0.9, arousal=0.8)
    out: list[tuple[float, float]] = []
    t = 0.0
    samples_per_tick = RATE * DT
    owed = 0.0
    for i in range(int(9.0 / DT)):
        if speak and i == int(3.0 / DT):
            assert buf.write(speech_pcm(2.0), speech=True)
        owed += samples_per_tick
        while owed >= BLOCK:
            buf.pull(BLOCK)
            owed -= BLOCK
        hold(mgr, holder)
        mgr._tick(t, DT)
        pose = mgr.get_commanded_pose()
        out.append((pose["head_roll_rad"], mgr._sent[CH_HEAD_TZ]))
        t += DT
    return out


def window(seq, start_s: float, end_s: float):
    return seq[int(start_s / DT):int(end_s / DT)]


@pytest.mark.parametrize("holder", ["mood", "emotion", None],
                         ids=["mood_pose_held", "emotion_pose_held", "no_pose"])
def test_a_spoken_clause_moves_the_head_about_the_held_pose(holder, monkeypatch):
    spoken = drive(holder, speak=True, monkeypatch=monkeypatch)
    quiet = drive(holder, speak=False, monkeypatch=monkeypatch)
    diff_roll = [a[0] - b[0] for a, b in zip(spoken, quiet, strict=True)]
    diff_z = [a[1] - b[1] for a, b in zip(spoken, quiet, strict=True)]

    # Before the speech, the two runs are one run: the pose alone.
    assert max(abs(d) for d in window(diff_roll, 0.0, 3.0)) < 1e-9

    # During it, the head is sent a sway and a bob...
    during_roll = window(diff_roll, 3.3, 5.0)
    during_z = window(diff_z, 3.3, 5.0)
    p2p_roll = math.degrees(max(during_roll) - min(during_roll))
    p2p_z = (max(during_z) - min(during_z)) * 1000.0
    assert p2p_roll > 2.0, f"no speech sway on the sent roll: {p2p_roll:.2f} deg peak to peak"
    assert p2p_z > 1.0, f"no speech bob on the sent height: {p2p_z:.2f} mm peak to peak"
    # ...ABOUT the pose: centred on it, not dragged off it toward neutral.
    mean_roll = math.degrees(sum(during_roll) / len(during_roll))
    assert abs(mean_roll) < 0.25 * p2p_roll, (
        f"the speech moved the head off its pose (mean {mean_roll:.2f} deg)")

    # After the last clause the pose is where the head goes back to.
    after_roll = window(diff_roll, 7.5, 9.0)
    after_z = window(diff_z, 7.5, 9.0)
    assert max(abs(d) for d in after_roll) < math.radians(0.2)
    assert max(abs(d) for d in after_z) < 0.0002


def test_the_pose_holder_really_holds_a_pose(monkeypatch):
    """Guard on the test above: its 'held pose' is not neutral."""
    mood = drive("mood", speak=False, monkeypatch=monkeypatch)
    emo = drive("emotion", speak=False, monkeypatch=monkeypatch)
    assert mood[int(2.5 / DT)][1] > 0.003          # the mood raised the head
    assert abs(math.degrees(emo[int(2.5 / DT)][0])) > 3.0   # thinking cocks it


def test_the_speaker_level_follows_the_speech_and_not_the_filler():
    buf = audiomod.SpeakerBuffer(RATE, prefill_ms=0.0)
    buf.write(speech_pcm(0.5), cue=True)
    for _ in range(10):
        buf.pull(BLOCK)
    assert speech_level(buf) == 0.0, "a cue is not speech"
    buf.write(speech_pcm(0.5), speech=True)
    for _ in range(10):
        buf.pull(BLOCK)
    assert 0.2 < speech_level(buf) <= 1.0
    for _ in range(int(4.0 * RATE / BLOCK)):
        buf.pull(BLOCK)
    assert speech_level(buf) == 0.0, "the level did not decay after the speech"
    buf.write(speech_pcm(0.5), speech=True)
    for _ in range(5):
        buf.pull(BLOCK)
    assert speech_level(buf) > 0.0
    buf.clear()
    assert speech_level(buf) == 0.0, "a barge leaves the head swaying"


def test_the_shell_feeds_the_speech_level_to_the_motion():
    """The wiring: a writer with a reader (the fault 0.8.32 had)."""
    cfg = configmod.Config(brain_url="", motion_enabled=True, audio_enabled=True,
                           tick_s=0.01)
    app = BodyShell(cfg, robot_sink=Robot(), install_logging=False)
    assert app.motion is not None and app.audio is not None
    assert app.motion._sample_amplitude() == 0.0
    app.audio.speaker.write(speech_pcm(0.5), speech=True)
    for _ in range(int(0.08 * RATE / BLOCK) + 10):
        app.audio.speaker.pull(BLOCK)
    assert app.motion._sample_amplitude() > 0.2


def test_each_stretch_of_speech_motion_is_one_journal_line(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="body.motion.manager")
    drive(None, speak=True, monkeypatch=monkeypatch)
    lines = [r.getMessage() for r in caplog.records if "speech-motion:" in r.getMessage()]
    assert len(lines) == 1, lines
    assert "peak amp 0.3" in lines[0] or "peak amp 0.2" in lines[0], lines[0]
