"""Brief 781: the scene collector 780's yardstick reads (`perception/scenes_kept.py`).

What the vision readers were given and what they answered, kept: a scene
event's SOURCE frames (the Pi's JPEGs, before `build_clip`'s downscale) with
its id, trigger, description and whether his speech stopped it; a gist call's
one frame with its reading. Driven through the real `SevStage._do` and
`GistStage._do` with the part-D doubles (no model, no camera, no cv2) and a
temporary root:

  an item's files and its sidecar line (a clip, an aborted clip, a gist);
  the two pacings (a clip per `CLIP_EVERY_S`; a gist frame only after
  `QUIET_S` with no item of either kind);
  the prune keeps a hard-linked file past two days and removes an unlinked one;
  a write failure, or an offer that raises, does not reach the emit path;
  nothing is written when `PERCEPTION_SCENES_KEPT=0`, and nothing on the offer.

Seen red on a30c8121a (no `perception.scenes_kept`, no `scenes=` on either
stage): every test fails there.
"""

from __future__ import annotations

import json
import os
import stat

import numpy as np
import pytest

from perception import gist as gist_mod
from perception import sev as sev_module
from tests.rules.test_perception_part_d_sev import (
    REPLY_EVENT,
    REPLY_SAID_NONE,
    _Client,
    _job,
    _Store,
)
from tests.rules.test_perception_part_d_sev import (
    _describe as _sev_describe,
)
from tests.rules.test_perception_part_d_sev import (
    _keyframes_never_default as _keyframes_never_default,  # noqa: F401 -- the tripwire, autouse
)
from tests.rules.test_perception_part_d_sev import (
    _stage as _sev_stage,
)

#: A wall clock derived from nothing but itself: the day is read off it.
WALL0 = 1_800_000_000.0
#: Stand-ins for the Pi's JPEGs: distinct bytes per frame, so "the source frames
#: as they arrived" is checked byte for byte.
FRAMES = [(WALL0 - 2.0 + 0.5 * n, b"\xff\xd8pi-frame-%02d\xff\xd9" % n) for n in range(9)]


def _scenes(root, **kw):
    from perception.scenes_kept import ScenesKept

    return ScenesKept(root, start_worker=False, **kw)


def _lines(root) -> list[dict]:
    out: list[dict] = []
    if not os.path.isdir(root):
        return out
    for day in sorted(os.listdir(root)):
        path = os.path.join(root, day, "scenes.jsonl")
        if os.path.exists(path):
            out += [json.loads(line) for line in open(path) if line.strip()]
    return out


def _sev(tmp_path, scenes, client=None, store=None):
    stage = _sev_stage(tmp_path, client=client, store=store, scenes=scenes,
                       wall=lambda: WALL0)
    return stage


def _job_with_frames() -> dict:
    job = _job()
    job["jpegs"] = list(FRAMES)
    job["trigger"] = "motion"
    return job


def _sev_do(stage, job) -> None:
    real = sev_module.build_clip
    sev_module.build_clip = lambda jpegs: sev_module.Clip(  # noqa: ARG005
        frames=list(jpegs), onset=jpegs[0][0], end=jpegs[-1][0], width=960,
        height=540, mp4=b"x" * 64, mux_ms=1.0)
    try:
        stage._do(job)
    finally:
        sev_module.build_clip = real
    stage._drain_rows()          # the rows are queued; the tick appends them


# ---- an item's files and its sidecar line -------------------------------

def test_a_clip_keeps_the_source_frames_and_one_sidecar_line(tmp_path):
    root = tmp_path / "scenes"
    scenes = _scenes(root)
    scenes.names_source = lambda: ["ryan"]
    store = _Store()
    stage = _sev(tmp_path, scenes, store=store)
    _sev_do(stage, _job_with_frames())
    assert not root.exists(), "the offer wrote to the disk; the write is the worker's"
    assert scenes.drain() == 1
    (line,) = _lines(root)
    (event,) = store.rows(sev_module.SEV_EVENT)
    assert line["kind"] == "clip"
    assert line["event_id"] == event["id"], "the item joins its sev_event row"
    assert line["trigger"] == "motion"
    assert line["reading"]["description"] == REPLY_EVENT, "the raw answer"
    assert line["reading"]["speech_stopped"] is False
    assert line["reading"]["event"] == "stands up"
    assert line["names"] == ["ryan"]
    assert len(line["head"]) == len(FRAMES) and len(line["frame_ts"]) == len(FRAMES)
    day = root / line["ts"][:10]
    assert len(line["files"]) == len(FRAMES)
    for name, (_, payload) in zip(line["files"], FRAMES, strict=True):
        assert (day / name).read_bytes() == payload, "not the Pi's bytes"
        assert stat.S_IMODE(os.stat(day / name).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(root).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(day).st_mode) == 0o700


def test_a_filtered_describe_is_kept_too_with_its_class(tmp_path):
    scenes = _scenes(tmp_path / "scenes")
    _sev_do(_sev(tmp_path, scenes, client=_Client(REPLY_SAID_NONE)), _job_with_frames())
    scenes.drain()
    (line,) = _lines(tmp_path / "scenes")
    assert line["reading"]["description"] == REPLY_SAID_NONE
    assert line["reading"]["result_class"] != sev_module.RESULT_EVENT


class _AbortingClient(_Client):
    def complete(self, messages, *, on_sent=None):  # noqa: ANN001
        self.calls.append(messages)
        if on_sent is not None:
            on_sent()
        raise sev_module.DescribeAborted("voice onset")


def test_a_clip_his_speech_stopped_says_so_and_has_no_description(tmp_path):
    scenes = _scenes(tmp_path / "scenes")
    _sev_do(_sev(tmp_path, scenes, client=_AbortingClient()), _job_with_frames())
    scenes.drain()
    (line,) = _lines(tmp_path / "scenes")
    assert line["reading"]["speech_stopped"] is True
    assert line["reading"]["description"] is None
    assert len(line["files"]) == len(FRAMES)


class _GistClient:
    def complete(self, messages):  # noqa: ANN001, ARG002
        return ("A man sits at a desk.\nactivity: desk\ninterruptible: 0.6\n"
                "people_in_frame: 1", {"prompt_tokens": 300, "completion_tokens": 44},
                "stop")

    def describe(self):
        return {"url": "http://example:8004", "model": "tier-b"}


class _GistFaces:
    def __init__(self, frame):
        self._frame = frame
        self.last = type("L", (), {"fresh": True, "etag": "e1",
                                   "frame_wh": (1920, 1080)})()


def _gist(scenes, wall):
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    frame[:, :, 1] = 200
    stage = gist_mod.GistStage(_GistFaces(frame), client=_GistClient(),
                               clock=lambda: 0.0, wall=lambda: wall[0], start=False,
                               scenes=scenes)
    return stage, frame


def test_a_gist_keeps_its_one_frame_full_size_with_the_reading(tmp_path):
    from PIL import Image

    scenes = _scenes(tmp_path / "scenes")
    stage, frame = _gist(scenes, [WALL0])
    stage._do((frame, "2027-01-15T08:00:00.000Z", "e1"))
    scenes.drain()
    (line,) = _lines(tmp_path / "scenes")
    assert line["kind"] == "gist"
    reading = line["reading"]
    assert reading["count"] == 1
    assert reading["activity"] == "desk"
    assert reading[gist_mod.INTERRUPTIBLE_KEY] == pytest.approx(0.6)
    assert line["frame_ts"] == ["2027-01-15T08:00:00.000Z"]
    (name,) = line["files"]
    with Image.open(tmp_path / "scenes" / line["ts"][:10] / name) as image:
        assert image.size == (1920, 1080), "the frame before the 640 px downscale"


def test_a_gist_keeps_the_pis_own_bytes_when_the_tick_held_them(tmp_path):
    scenes = _scenes(tmp_path / "scenes")
    stage, frame = _gist(scenes, [WALL0])
    pi = b"\xff\xd8the-pi-jpeg\xff\xd9"
    stage._do((frame, "2027-01-15T08:00:00.000Z", "e1", "b",
               {"payload": pi, "heads": [None]}))
    scenes.drain()
    (line,) = _lines(tmp_path / "scenes")
    assert (tmp_path / "scenes" / line["ts"][:10] / line["files"][0]).read_bytes() == pi
    assert line["reading"]["source"] == "pi_jpeg"


# ---- the two pacings ------------------------------------------------------

def test_a_clip_is_kept_unless_one_was_kept_in_the_pacing_window(tmp_path):
    from perception.scenes_kept import CLIP_EVERY_S

    scenes = _scenes(tmp_path / "scenes")
    kw = dict(event_id="sev_1", trigger="motion", description="d", speech_stopped=False)
    assert scenes.offer_clip(FRAMES, wall=WALL0, **kw) is True
    assert scenes.offer_clip(FRAMES, wall=WALL0 + CLIP_EVERY_S - 1, **kw) is False
    assert scenes.offer_clip(FRAMES, wall=WALL0 + CLIP_EVERY_S, **kw) is True
    scenes.drain()
    assert len(_lines(tmp_path / "scenes")) == 2
    assert scenes.counters.skipped_paced == 1


def test_rcpt8_the_clip_pacing_is_the_briefs_sixty_seconds(tmp_path):
    """Planning (rcpt8): a kept frame measured 104 KB, not the 235 KB 781's
    120 s was projected on, so the pacing goes back to the brief's 60 s: a
    clip a minute after the last one is kept, one at 59 s is not."""
    scenes = _scenes(tmp_path / "scenes")
    kw = dict(event_id="sev_1", trigger="motion", description="d", speech_stopped=False)
    assert scenes.offer_clip(FRAMES, wall=WALL0, **kw) is True
    assert scenes.offer_clip(FRAMES, wall=WALL0 + 59, **kw) is False
    assert scenes.offer_clip(FRAMES, wall=WALL0 + 60, **kw) is True


def test_a_gist_frame_is_kept_only_after_the_quiet_window_of_either_kind(tmp_path):
    from perception.scenes_kept import QUIET_S

    scenes = _scenes(tmp_path / "scenes")
    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    reading = {"count": 1, "activity": "desk"}
    assert scenes.offer_gist(frame, wall=WALL0, frame_ts=None, reading=reading)
    assert not scenes.offer_gist(frame, wall=WALL0 + 60, frame_ts=None, reading=reading)
    # a clip resets the quiet window: him moving is not the quiet stratum
    assert scenes.offer_clip(FRAMES, wall=WALL0 + 200, event_id="sev_1",
                             trigger="motion", description="d", speech_stopped=False)
    assert not scenes.offer_gist(frame, wall=WALL0 + QUIET_S + 1, frame_ts=None,
                                 reading=reading), "a clip was kept 101 s before"
    assert scenes.offer_gist(frame, wall=WALL0 + 200 + QUIET_S, frame_ts=None,
                             reading=reading)
    scenes.drain()
    assert [r["kind"] for r in _lines(tmp_path / "scenes")] == ["gist", "clip", "gist"]


def test_a_gist_frame_does_not_hold_back_a_clip(tmp_path):
    scenes = _scenes(tmp_path / "scenes")
    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    assert scenes.offer_gist(frame, wall=WALL0, frame_ts=None, reading={})
    assert scenes.offer_clip(FRAMES, wall=WALL0 + 1, event_id="sev_1",
                             trigger="motion", description="d", speech_stopped=False)


# ---- the prune: two days, except a hard-linked file ------------------------

def test_the_prune_keeps_a_linked_file_and_removes_an_unlinked_one(tmp_path):
    root = tmp_path / "scenes"
    yardstick = tmp_path / "yardstick"
    yardstick.mkdir()
    scenes = _scenes(root)
    midnight = (WALL0 // 86400 + 1) * 86400          # the next UTC day boundary
    scenes.offer_clip(FRAMES[:2], wall=midnight + 60, event_id="sev_old",
                      trigger="motion", description="d", speech_stopped=False)
    scenes.drain()
    (first,) = _lines(root)
    old_day = root / first["ts"][:10]
    linked, unlinked = (old_day / n for n in first["files"])
    os.link(linked, yardstick / linked.name)        # 780's freeze
    for d in range(1, 3):                           # two newer days
        scenes.offer_clip(FRAMES[:2], wall=midnight + d * 86400 + 60,
                          event_id=f"sev_{d}", trigger="motion", description="d",
                          speech_stopped=False)
        scenes.drain()
    assert linked.exists(), "the ring removed a file 780's sample links"
    assert not unlinked.exists(), "an unlinked file past two days survived"
    assert not (old_day / "scenes.jsonl").exists()
    assert (yardstick / linked.name).read_bytes() == FRAMES[0][1]
    newer = sorted(p.name for p in root.iterdir() if p != old_day)
    assert len(newer) == 2
    assert scenes.counters.linked_kept == 1
    # once 780 lets go of it, the next write removes it and its day
    os.unlink(yardstick / linked.name)
    scenes.offer_clip(FRAMES[:2], wall=midnight + 2 * 86400 + 600, event_id="sev_x",
                      trigger="motion", description="d", speech_stopped=False)
    scenes.drain()
    assert not old_day.exists()


# ---- a failure never reaches the emit path --------------------------------

def test_a_write_failure_does_not_reach_the_emit_path(tmp_path):
    blocked = tmp_path / "not-a-dir"
    blocked.write_bytes(b"")                        # the root cannot be made
    scenes = _scenes(blocked / "scenes")
    store = _Store()
    stage = _sev(tmp_path, scenes, store=store)
    _sev_do(stage, _job_with_frames())
    scenes.drain()                                  # the write fails here
    assert scenes.counters.failures == 1
    assert len(store.rows(sev_module.SEV_EVENT)) == 1, "the event did not emit"
    assert stage.counters.emitted == 1
    assert stage.last_error is None


class _Raising:
    def clip_due(self, wall):  # noqa: ARG002
        raise RuntimeError("collector broken")

    def offer_clip(self, *a, **kw):  # noqa: ARG002
        raise RuntimeError("collector broken")

    def gist_due(self, wall):  # noqa: ARG002
        raise RuntimeError("collector broken")

    def offer_gist(self, *a, **kw):  # noqa: ARG002
        raise RuntimeError("collector broken")


def test_an_offer_that_raises_does_not_reach_the_emit_path_or_the_fold(tmp_path):
    store = _Store()
    stage = _sev(tmp_path, _Raising(), store=store)
    _sev_do(stage, _job_with_frames())
    assert len(store.rows(sev_module.SEV_EVENT)) == 1
    gist, frame = _gist(_Raising(), [WALL0])
    gist._do((frame, "2027-01-15T08:00:00.000Z", "e1"))
    assert gist.counters.ok == 1 and gist.fold() is not None


# ---- the one setting -------------------------------------------------------

def test_nothing_is_written_when_the_setting_is_zero(tmp_path, monkeypatch):
    from perception import scenes_kept

    monkeypatch.setenv(scenes_kept.ENABLE_ENV, "0")
    assert scenes_kept.enabled_from_env() is False
    scenes = _scenes(tmp_path / "scenes", enabled=scenes_kept.enabled_from_env())
    _sev_do(_sev(tmp_path, scenes), _job_with_frames())
    gist, frame = _gist(scenes, [WALL0 + 1000])
    gist._do((frame, "2027-01-15T08:00:00.000Z", "e1"))
    assert scenes.drain() == 0
    assert not (tmp_path / "scenes").exists()
    monkeypatch.delenv(scenes_kept.ENABLE_ENV)
    assert scenes_kept.enabled_from_env() is True, "it lands on"


def test_the_existing_describe_path_is_unchanged_without_a_collector(tmp_path):
    store = _Store()
    stage = _sev_stage(tmp_path, store=store)
    assert stage.scenes is None
    _sev_describe(stage)
    stage._drain_rows()
    assert len(store.rows(sev_module.SEV_EVENT)) == 1
