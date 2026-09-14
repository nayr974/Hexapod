"""The +5 h 21 m step, simulated, and the sequence that does not notice it.

results 37 B.1.5, measured on the robot: `RTC time: n/a`; this boot's journal
starts at 12:16:14 BST and timesyncd logged a **+5 h 21 m step at 17:37:22**,
five minutes after the daemon had started by its own reckoning. Every boot
after a power cut does this.

The trap that makes it worth a test file: **before the step, the wall clock
did not look wrong.** It read 12:16 on 2026-09-13, a plausible time. So no
range check on the value catches it, and a frame timestamp taken from the
wall clock in those minutes is hours in the past and the brain believes it.
"""

from __future__ import annotations

import pathlib

from body.shell import clock as clockmod
from body.shell import framesource

#: The measured step, to the second: 17:37:22 - 12:16:14 = 5 h 21 m 8 s.
STEP_S = 5 * 3600 + 21 * 60 + 8

#: 2026-09-13T12:16:14+01:00, the wall clock the Pi believed at boot.
BOOT_WALL = 1_789_298_174.0


class FakeClocks:
    """One monotonic clock that never jumps, one wall clock that does."""

    def __init__(self) -> None:
        self.mono_s = 1000.0
        self.offset_s = 0.0

    def mono(self) -> float:
        return self.mono_s

    def wall(self) -> float:
        return BOOT_WALL + (self.mono_s - 1000.0) + self.offset_s

    def advance(self, seconds: float) -> None:
        self.mono_s += seconds

    def step(self, seconds: float) -> None:
        self.offset_s += seconds


def make_clock(tmp_path, *, synced: bool = False):
    fakes = FakeClocks()
    marker = tmp_path / "synchronized"
    if synced:
        marker.write_text("")
    clock = clockmod.Clock(mono=fakes.mono, wall=fakes.wall, marker_path=str(marker))
    return fakes, clock, marker


def test_uptime_is_monotonic_and_a_clock_step_does_not_move_it(tmp_path) -> None:
    fakes, clock, _ = make_clock(tmp_path)
    fakes.advance(300.0)
    assert clock.uptime_s() == 300.0
    fakes.step(STEP_S)
    assert clock.uptime_s() == 300.0


def test_the_step_is_detected_once_with_its_size(tmp_path) -> None:
    fakes, clock, _ = make_clock(tmp_path)
    fakes.advance(300.0)
    assert clock.poll() is None  # drift-free so far
    fakes.step(STEP_S)
    step = clock.poll()
    assert step is not None
    assert round(step.delta_s) == STEP_S == 19268
    # Reported once, not on every tick afterwards.
    fakes.advance(1.0)
    assert clock.poll() is None
    assert len(clock.steps) == 1


def test_an_unsynced_clock_refuses_to_produce_a_wall_timestamp(tmp_path) -> None:
    """The whole point: absent, not wrong."""
    fakes, clock, marker = make_clock(tmp_path, synced=False)
    fakes.advance(10.0)
    assert clock.wall_clock_synced() is False
    assert clock.iso_at(clock.mono()) is None

    marker.write_text("")
    assert clock.wall_clock_synced() is True
    stamp = clock.iso_at(clock.mono())
    assert stamp is not None and stamp.endswith("Z") and stamp[-5] == "."


def test_a_plausible_looking_wall_clock_is_still_not_evidence(tmp_path) -> None:
    """Seen to fail: a range check on the VALUE passes the exact failure case.

    This is the assertion that would have been written by anyone who had not
    read B.1.5, and it is why `wall_clock_synced` asks the marker file.
    """
    fakes, clock, _ = make_clock(tmp_path, synced=False)
    wrong_but_plausible = clock.wall()
    assert wrong_but_plausible > clockmod.WALL_SANE_FLOOR_S  # "looks fine"
    assert clock.wall_clock_synced() is False  # and is five hours out


def test_the_sequence_never_goes_backwards_across_a_clock_step(tmp_path) -> None:
    """The test that matters (task 37 B.2 brief), end to end.

    A file source whose mtimes are written by the same wall clock that steps:
    the sequence, the capture instants and the ages all have to survive it.
    """
    fakes, clock, _ = make_clock(tmp_path)
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8frame-0")
    source = framesource.FileSource(str(jpeg))
    store = framesource.FrameStore(source, clock, salt="deadbeef")

    seqs: list[int] = []
    monos: list[float] = []

    def capture(n: int) -> None:
        fakes.advance(0.1)
        jpeg.write_bytes(b"\xff\xd8frame-%d" % n)
        # The FILE's mtime comes from the wall clock, which is the liar.
        wall = fakes.wall()
        import os

        os.utime(jpeg, (wall, wall))
        frame = store.poll()
        assert frame is not None
        seqs.append(frame.seq)
        monos.append(frame.mono_s)

    for n in range(1, 4):
        capture(n)
    fakes.step(STEP_S)          # <- timesyncd, five minutes into the boot
    clock.poll()
    for n in range(4, 7):
        capture(n)
    fakes.step(-2.0)            # <- and a step BACKWARDS, for good measure
    clock.poll()
    for n in range(7, 10):
        capture(n)

    assert seqs == list(range(1, 10))
    assert seqs == sorted(seqs)
    assert monos == sorted(monos)
    assert all(b - a > 0 for a, b in zip(monos, monos[1:], strict=False))
    # Age is measured against the monotonic clock, so it stays small even
    # though the file's mtime jumped five hours.
    age_s = clock.mono() - store.latest().mono_s
    assert 0.0 <= age_s < 1.0
    assert store.camera_state(stale_s=3.0) == "ok"
    assert len(clock.steps) == 2


def test_the_etag_keeps_the_shape_perception_parses(tmp_path) -> None:
    """One implementation, not two: perception's own parser reads it.

    `perception/ingest_head.py` `parse_etag` splits `"<salt>-j<seq>"` into the
    per-boot salt and the capture counter. A reader and a writer share the
    key as one constant, never as two strings (CLAUDE.md).
    """
    from perception.ingest_head import parse_etag

    fakes, clock, _ = make_clock(tmp_path)
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8one")
    store = framesource.FrameStore(framesource.FileSource(str(jpeg)), clock, salt="6aa6d20f")
    fakes.advance(0.1)
    store.poll()
    salt, seq = parse_etag(store.etag())
    assert (salt, seq) == ("6aa6d20f", 1)


def test_a_source_that_was_never_configured_reports_unknown(tmp_path) -> None:
    """Contract 3.10: a checker that could not run reports `unknown`, never `ok`."""
    _, clock, _ = make_clock(tmp_path)
    store = framesource.FrameStore(framesource.NullSource(), clock)
    assert store.camera_state(stale_s=3.0) == "unknown"
    assert store.poll() is None
    assert store.seq == 0


def test_a_configured_source_with_no_frames_is_a_fault_not_unknown(tmp_path) -> None:
    _, clock, _ = make_clock(tmp_path)
    store = framesource.FrameStore(
        framesource.FileSource(str(tmp_path / "absent.jpg")), clock
    )
    assert store.camera_state(stale_s=3.0) == "fault"


def test_a_stale_frame_becomes_a_fault(tmp_path) -> None:
    fakes, clock, _ = make_clock(tmp_path)
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8one")
    store = framesource.FrameStore(framesource.FileSource(str(jpeg)), clock)
    store.poll()
    assert store.camera_state(stale_s=3.0) == "ok"
    fakes.advance(4.0)
    assert store.camera_state(stale_s=3.0) == "fault"


def test_the_source_spec_parser(tmp_path) -> None:
    assert isinstance(framesource.build("none"), framesource.NullSource)
    assert isinstance(framesource.build(""), framesource.NullSource)
    assert isinstance(framesource.build("nonsense"), framesource.NullSource)
    assert isinstance(framesource.build("file:/tmp/x.jpg"), framesource.FileSource)
    d = framesource.build("dir:/tmp/tee")
    assert isinstance(d, framesource.DirectorySource) and d.pattern == "*.jpg"
    d2 = framesource.build("dir:/tmp/tee:*.jpeg")
    assert d2.pattern == "*.jpeg"


def test_the_directory_source_takes_the_newest(tmp_path) -> None:
    fakes, clock, _ = make_clock(tmp_path)
    tee = tmp_path / "tee"
    tee.mkdir()
    import os

    (tee / "a.jpg").write_bytes(b"\xff\xd8a")
    os.utime(tee / "a.jpg", (1000, 1000))
    (tee / "b.jpg").write_bytes(b"\xff\xd8bb")
    os.utime(tee / "b.jpg", (2000, 2000))
    store = framesource.FrameStore(framesource.DirectorySource(str(tee)), clock)
    frame = store.poll()
    assert frame.data == b"\xff\xd8bb"
    assert pathlib.Path(frame.origin).name == "b.jpg"
    assert store.poll() is None  # nothing new
