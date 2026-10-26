"""Task 33 Part C.3's producer: `perception/frame_snapshot.py`.

The console route that serves this file is tested in
`tests/contract/test_console_perception_views.py`, against JPEGs that test
writes itself. This file tests the other end, and the one assertion neither
end can make alone: that a JPEG THIS stage really encodes is one the brain's
route really accepts -- same bytes, same SOF, inside the bound.

Nothing here starts a tick, opens a camera, or writes to `$XDG_RUNTIME_DIR`:
the frame is a numpy array and the path is `tmp_path`.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
from brain.console.api import FRAME_BOUND_FALLBACK, jpeg_size  # noqa: E402
from perception.frame_snapshot import (  # noqa: E402
    MAX_BYTES,
    MAX_PX,
    FrameSnapshot,
    default_frame_path,
    encode,
    frame_path_from_env,
)
from perception.ingest_head import (  # noqa: E402
    CAMERA_DARK,
    CAMERA_FROZEN,
    CAMERA_OK,
    Frame,
    FrameSlot,
)


def _encoder_available() -> bool:
    try:
        import cv2  # noqa: F401
        return True
    except ImportError:
        try:
            import PIL  # noqa: F401
            return True
        except ImportError:
            return False


needs_encoder = pytest.mark.skipif(
    not _encoder_available(),
    reason="neither cv2 nor Pillow is in this venv; the encode cannot run here",
)


def _frame(w: int = 1920, h: int = 1080) -> Frame:
    """A decoded frame, as `ingest_head` hands one on. Noise, not a flat
    colour: a flat frame compresses to a few hundred bytes and would make the
    size assertions vacuous."""
    rng = np.random.default_rng(0)
    image = rng.integers(0, 255, size=(h, w, 3), dtype=np.uint8)
    return Frame(etag='"abc-j1"', seq=1, salt=None, recv_ts="2026-09-12T21:00:00.000Z",
                 recv_monotonic=0.0, fetch_ms=1.0, decode_ms=1.0,
                 bytes_len=1234, image=image, decoder="cv2")


def _slot(*, fresh: bool = True, camera: str = CAMERA_OK, frame: Frame | None = None,
          age_s: float = 0.0) -> FrameSlot:
    return FrameSlot(frame=_frame() if frame is None and fresh else frame,
                     fresh=fresh, age_s=age_s, camera=camera,
                     camera_ok=camera == CAMERA_OK, dark_s=0.0, frozen_s=0.0)


class _Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


# ------------------------------------------------------------------ the path


def test_the_path_default_is_the_runtime_directory(monkeypatch) -> None:
    """`faces_feed.default_faces_path`'s two branches, for its reasons: tmpfs
    first, because this is rewritten every second and is worth no disk."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/4242")
    assert default_frame_path() == "/run/user/4242/hexapod/frame.jpg"
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    assert default_frame_path().endswith("/.local/state/hexapod/frame.jpg")


def test_the_env_name_overrides_the_default(monkeypatch) -> None:
    """One name, read by BOTH sides. `deploy/brain.env.example` and
    `deploy/perception.env.example` carry the same absolute path."""
    monkeypatch.setenv("PERCEPTION_FRAME_PATH", "/somewhere/else.jpg")
    assert frame_path_from_env() == "/somewhere/else.jpg"


# --------------------------------------------------------------- caveat 8


def test_a_stale_or_dark_tick_writes_nothing(tmp_path: Path) -> None:
    """CAVEAT 8 AT THIS SEAM, and it is the whole reason the stage exists in
    this shape. The route serves the file by its MTIME, so rewriting the same
    picture on a frozen camera would make the thumbnail keep getting younger
    while the camera is dead -- a page that says "the camera's last frame" and
    means it less every second. Only a fresh frame is written.
    """
    stage = FrameSnapshot(None, path=tmp_path / "frame.jpg", clock=_Clock())
    frozen = _frame()
    stage(_slot(fresh=False, camera=CAMERA_FROZEN, frame=frozen, age_s=20.0))
    stage(_slot(fresh=False, camera=CAMERA_DARK, frame=None, age_s=60.0))
    stage(_slot(fresh=True, camera=CAMERA_DARK, frame=frozen))
    assert not (tmp_path / "frame.jpg").exists()
    assert stage.counters.writes == 0
    assert stage.counters.skipped_stale == 3
    assert stage.counters.ticks == 3


@needs_encoder
def test_the_cadence_is_a_human_s_and_not_the_camera_s(tmp_path: Path) -> None:
    """`SNAPSHOT_EVERY_S`. A tick that is not due does no encode at all, which
    is what makes the stage cheap enough to leave attached."""
    clock = _Clock()
    stage = FrameSnapshot(None, path=tmp_path / "frame.jpg", clock=clock, every_s=1.0)
    for _ in range(8):            # one second of ticks at 8 Hz
        stage(_slot())
        clock.t += 0.125
    assert stage.counters.writes == 1
    assert stage.counters.skipped_cadence == 7
    clock.t += 1.0
    stage(_slot())
    assert stage.counters.writes == 2


# ---------------------------------------------------------------- the bound


@needs_encoder
def test_the_written_frame_is_downscaled_and_small(tmp_path: Path) -> None:
    path = tmp_path / "frame.jpg"
    stage = FrameSnapshot(None, path=path, clock=_Clock())
    stage(_slot())
    assert stage.counters.writes == 1
    blob = path.read_bytes()
    assert 0 < len(blob) <= MAX_BYTES
    size = jpeg_size(blob)
    assert size is not None, "the brain's SOF reader must be able to size it"
    assert max(size) == MAX_PX, "the longest edge is fitted to MAX_PX"
    assert size == (MAX_PX, round(1080 * MAX_PX / 1920)), "the aspect is kept"
    assert stage.counters.wh_last == list(size) or tuple(stage.counters.wh_last) == size


@needs_encoder
def test_what_this_stage_writes_is_what_the_brain_s_route_accepts() -> None:
    """The loop closed. A 1920x1080 frame encoded here is inside the bound the
    console route checks it against -- `frame{w,h}` from the faces feed, which
    is the same decoded frame. Neither end can assert this alone: the producer
    does not know the bound and the reader does not know the encoder.
    """
    blob = encode(_frame(1920, 1080).image)
    size = jpeg_size(blob)
    assert size is not None
    assert size[0] <= FRAME_BOUND_FALLBACK[0] and size[1] <= FRAME_BOUND_FALLBACK[1]
    assert len(blob) <= MAX_BYTES


# --------------------------------------------------------------- the writing


@needs_encoder
def test_the_write_is_atomic_and_leaves_no_temporary_behind(tmp_path: Path) -> None:
    """rules 13's shape: tmp-then-rename, so a reader never sees a torn file."""
    stage = FrameSnapshot(None, path=tmp_path / "frame.jpg", clock=_Clock())
    stage(_slot())
    assert sorted(p.name for p in tmp_path.iterdir()) == ["frame.jpg"]


@needs_encoder
def test_an_encode_failure_costs_the_frame_and_never_the_tick(tmp_path: Path) -> None:
    """A thumbnail nobody's decision depends on must not be able to stop the
    tick. The call returns; the counter records it."""
    stage = FrameSnapshot(None, path=tmp_path / "frame.jpg", clock=_Clock())
    bad = _frame()
    bad.image = object()          # neither an array nor anything `as_bgr` knows
    stage(_slot(frame=bad))
    assert not (tmp_path / "frame.jpg").exists()
    assert stage.counters.skipped_empty + stage.counters.write_failures == 1


@needs_encoder
def test_describe_reports_what_a_run_should_record(tmp_path: Path) -> None:
    """`build_stages` puts this on the `tick_started` row, so the cost of
    turning the switch on is answered by the run's own record."""
    stage = FrameSnapshot(None, path=tmp_path / "frame.jpg", clock=_Clock())
    stage(_slot())
    d = stage.describe()
    assert d["path"].endswith("frame.jpg")
    assert d["writes"] == 1 and d["bytes_last"] > 0
    assert d["encode_ms"] > 0.0
    assert d["max_px"] == MAX_PX and d["max_bytes"] == MAX_BYTES
    assert set(d["skipped"]) == {"cadence", "stale", "empty"}


# -------------------------------------------------------- the stage is OFF


def test_the_stage_is_not_attached_unless_the_env_says_so(monkeypatch) -> None:
    """The switch task 33 Part A's gate (a) depends on.

    Gate (a) records that the deployed tick's `tick_started` row names its
    SEVEN stages. This stage would make it eight. `PERCEPTION_FRAME_SNAPSHOT`
    ships off so that this slice cannot move a gate it does not own -- unlike
    `PERCEPTION_OBJECTS` and `PERCEPTION_GIST`, which default ON.
    """
    from perception import tick as tick_mod

    monkeypatch.delenv(tick_mod.SNAPSHOT_ENV, raising=False)
    assert tick_mod._env_on(tick_mod.SNAPSHOT_ENV, default=False) is False
    monkeypatch.setenv(tick_mod.SNAPSHOT_ENV, "1")
    assert tick_mod._env_on(tick_mod.SNAPSHOT_ENV, default=False) is True
    # and the two that ship on are unchanged by this slice
    monkeypatch.delenv(tick_mod.OBJECTS_ENV, raising=False)
    monkeypatch.delenv(tick_mod.GIST_ENV, raising=False)
    assert tick_mod._env_on(tick_mod.OBJECTS_ENV) is True
    assert tick_mod._env_on(tick_mod.GIST_ENV) is True


def test_the_mtime_is_the_freshness_the_route_reads(tmp_path: Path) -> None:
    """There is no sidecar and no `ts` field: the route ages the file by its
    mtime. Written down as a test because it is a contract between two
    processes that share no code -- and because `write_jpeg`'s rename is what
    makes the mtime the write's instant rather than the open's.
    """
    from perception.frame_snapshot import write_jpeg

    path = tmp_path / "frame.jpg"
    before = time.time()
    write_jpeg(path, b"\xff\xd8\xff\xd9")
    #: THE MESSAGE NAMES THE AGE (280 step 7). This test is one of the five
    #: declared clock-shift ARTEFACTS, exempt because the reference is the mtime
    #: of a file IT WROTE -- and under `--tb=line` the failure printed two bare
    #: floats, so the property that earns the exemption was nowhere in the gate's
    #: input. `age_s` is the spelling the other four artefacts print, kept
    #: identical on purpose: one evidence pattern, not five.
    assert path.stat().st_mtime >= before - 1.0, (
        f"age_s {before - path.stat().st_mtime:.0f} of a file this test just "
        f"wrote: the clock has moved out from under its mtime")
    assert path.read_bytes() == b"\xff\xd8\xff\xd9"
