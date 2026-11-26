"""Brief 469: the head holds still when nothing moved.

Decision 179 and its ruling (Ryan: "it looks at it's taret and wobbles on a
exact 3hz frequency"). The camera rides the head, so a face target computed
from a frame captured while the head was still moving is the head correcting
its own motion: a loop. The relay's answer is MOVE, THEN LOOK -- no new Follow
target from a frame captured before the head settled on the last one, each
step half the error, a 2 degree deadband -- plus no explore<->orient flip in an
empty room, one `who`, and a reach verdict that says the head follows while it
does.

Every test here was run against the pre-469 tree and failed there. The new
names are read with `getattr` and a default so that run fails on BEHAVIOUR and
not on an import.
"""

from __future__ import annotations

import json
import math
import pathlib
import random

import brain.body.gaze_policy as gp
import brain.body.gaze_relay as gr
from brain.body import orient, v2
from brain.body.gaze_policy import Explore, Follow, GazePolicyDriver, Orient
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.body.orient import OrientReflex

SESSION = "reachy"
T0 = 1_800_000_000.0
DEADBAND = getattr(gp, "FOLLOW_DEADBAND_DEG", 2.0)
STEP = getattr(gp, "FOLLOW_STEP_FRACTION", 0.5)
FOLLOWING = getattr(gr, "REACH_FOLLOWING", "following")
#: perception's latency, capture to the relay: the ruling's 170 ms.
LATENCY_S = 0.17


def ryan(yaw: float, pitch: float = 0.0, *, captured: float,
         who: str = "id:Ryan", track: int = 6) -> dict:
    """One 4.10.1 face target from the brain's own builder."""
    return v2.build_gaze_target(
        yaw_deg=yaw, pitch_deg=pitch, frame_ts=gp._iso(captured), ttl_ms=400,
        ts=gp._iso(captured + LATENCY_S), track_id=track,
        label="Ryan" if who == "id:Ryan" else None, who=who)


def _yaw(frame: dict | None) -> float | None:
    if isinstance(frame, dict) and isinstance(frame.get("target"), dict):
        return float(frame["target"]["yaw_deg"])
    return None


# ---- (1) a target that did not move is not sent ---------------------------


def test_twenty_jittering_frames_send_one_target_and_a_real_move_sends_at_once():
    driver = GazePolicyDriver(Follow("id:Ryan"), rng=random.Random(1), at=T0)
    jitter = random.Random(469)
    at = T0
    sent: list[float] = []
    for _ in range(20):
        at += 0.15
        box = 30.0 + jitter.uniform(-0.9, 0.9)
        out = driver.on_frame(ryan(box, 1.0 + jitter.uniform(-0.5, 0.5),
                                   captured=at - LATENCY_S), at)
        assert out is not None, "the body's TTL is kept: the held target is re-sent"
        sent.append(_yaw(out))
    assert len({round(y, 6) for y in sent}) == 1, \
        f"a box jittering under {DEADBAND} deg sent {len(set(sent))} targets"
    held = sent[0]
    # he leans: six degrees, past the deadband, and it goes at once
    at += 0.15
    out = _yaw(driver.on_frame(ryan(held + 6.0, captured=at - LATENCY_S), at))
    assert out is not None and out > held + DEADBAND / 2.0, (held, out)
    assert math.isclose(out, held + STEP * 6.0, abs_tol=1e-6), \
        "the step is a fraction of the error, not the whole of it"


def test_a_settled_head_alone_opens_the_next_look():
    """No new target from a frame captured before the head settled."""
    driver = GazePolicyDriver(Follow("id:Ryan"), rng=random.Random(1), at=T0)
    at = T0 + 1.0
    driver.on_frame(ryan(10.0, captured=at - LATENCY_S), at)
    # the head starts moving and reports it
    driver.note_pose(2.0, 0.0, True, at + 0.1)
    # a frame captured mid-move, far off: refused as a look, held
    out = _yaw(driver.on_frame(ryan(25.0, captured=at + 0.1), at + 0.27))
    assert out == 10.0
    driver.note_pose(9.5, 0.0, False, at + 0.4)       # settled
    out = _yaw(driver.on_frame(ryan(25.0, captured=at + 0.5), at + 0.67))
    assert math.isclose(out, 10.0 + STEP * 15.0)


def test_a_simulated_head_with_the_camera_on_it_settles_inside_two_moves():
    """The ruling's loop, reproduced: a still face, a head spring at gain 0.95,
    a camera on the head every 180 ms and 170 ms of delay to the relay, the
    target computed from the head pose at REPORT time and the image at
    CAPTURE time (`perception/gaze.py:head_frame_target`). Pre-469 the relay
    passed every frame and the head rang; now it settles."""
    face = 20.0
    driver = GazePolicyDriver(Follow("id:Ryan"), rng=random.Random(1), at=T0)
    note_pose = getattr(driver, "note_pose", None)
    dt, omega, gain = 0.005, 18.0, 0.95
    h, v, cmd = 0.0, 0.0, 0.0
    t = T0
    end = T0 + 6.0
    captures: list[tuple[float, float]] = []
    next_cap, next_pose = T0, T0
    commanded: list[float] = []
    tail: list[float] = []
    while t < end:
        if t >= next_cap:
            captures.append((t, h))
            next_cap += 0.18
        while captures and captures[0][0] + LATENCY_S <= t:
            tc, hc = captures.pop(0)
            target = h + (face - hc)          # pose now, image then
            out = _yaw(driver.on_frame(ryan(target, captured=tc), t))
            if out is not None:
                if not commanded or out != commanded[-1]:
                    commanded.append(out)
                cmd = out
        if note_pose is not None and t >= next_pose:
            note_pose(h, 0.0, abs(v) > 2.0, t)
            next_pose += 0.1
        a = omega * omega * (gain * cmd - h) - 2.0 * omega * v
        v += a * dt
        h += v * dt
        t += dt
        if t > end - 3.0:
            tail.append(h)
    swing = max(tail) - min(tail)
    assert swing < 0.5, f"the head rings: {swing:.2f} deg peak to peak in the last 3 s"
    assert len(commanded) <= 2, f"{len(commanded)} moves for a still face"


# ---- (2) no flip in an empty room -----------------------------------------


def test_an_empty_room_with_a_steady_sound_orients_once(tmp_path, monkeypatch):
    # BRIEF 652b: the body reads 0..180 with 90 ahead and the side unproven;
    # this drives the mechanics, so it names one (`low`: 90 - reading is left).
    monkeypatch.setattr(orient, "DOA_LEFT_END", "low")
    ahead = orient.DOA_AHEAD_DEG
    at = [T0]
    relay = GazeRelay(Hub(), session_id=SESSION, path=tmp_path / "absent.json",
                      clock=lambda: at[0],
                      policy=GazePolicyDriver(Explore(), rng=random.Random(1), at=T0))
    reflex = OrientReflex(relay)
    kinds: list[str] = []
    for i in range(int(60.0 / 0.125)):
        at[0] += 0.125
        relay.poll()
        if i % 8 == 0:                      # the body's DoA, 1 Hz, one source
            reflex.feed(ahead - 80.0 + (1.0 if (i // 8) % 2 else -1.0), None, 0.0, at[0])
        kind = relay.policy.policy.kind
        if not kinds or kinds[-1] != kind:
            kinds.append(kind)
    assert kinds.count("orient") == 1, f"the policy flipped: {kinds}"
    assert isinstance(relay.policy.policy, Explore), "it rests in Explore"
    # something NEW -- a sound from the other side -- is still oriented to
    reflex.feed(ahead + 80.0, None, 0.0, at[0])
    at[0] += 1.0
    assert reflex.feed(ahead + 79.0, None, 0.0, at[0]) is True
    assert isinstance(relay.policy.policy, Orient)


# ---- (3) one who ----------------------------------------------------------


def test_an_unnamed_id_beside_ryan_never_becomes_who(tmp_path):
    at = [T0]
    relay = GazeRelay(Hub(), session_id=SESSION, path=tmp_path / "absent.json",
                      clock=lambda: at[0],
                      policy=GazePolicyDriver(Follow("id:Ryan"), rng=random.Random(1),
                                              at=T0))
    whos: set[str | None] = set()
    for i in range(40):
        at[0] += 0.2
        relay.policy.on_frame(ryan(5.0, captured=at[0] - LATENCY_S), at[0])
        if i % 4 == 0:
            relay.policy.on_frame(
                ryan(-30.0, captured=at[0] - LATENCY_S, who="anon:4d3e23", track=9),
                at[0])
            relay.set_policy(Follow("anon:4d3e23"), now=at[0])
        whos.add(relay.policy.policy.who)
    assert whos == {"id:Ryan"}, whos
    # with nobody named in frame, an unnamed person is followed as today
    at[0] += 30.0
    relay.policy.on_frame(
        ryan(-30.0, captured=at[0] - LATENCY_S, who="anon:4d3e23", track=9), at[0])
    relay.set_policy(Follow("anon:4d3e23"), now=at[0])
    assert relay.policy.policy.who == "anon:4d3e23"


# ---- (4) the verdict reads true -------------------------------------------


def test_the_verdict_is_following_while_follow_frames_are_sent(tmp_path):
    path = tmp_path / "gaze.json"
    at = [T0]
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path=path, clock=lambda: at[0],
                      policy=GazePolicyDriver(Follow("id:Ryan"), rng=random.Random(1),
                                              at=T0))
    jitter = random.Random(4)
    for seq in range(1, 25):
        at[0] += 0.1875
        frame = ryan(12.0 + jitter.uniform(-0.5, 0.5), captured=at[0] - LATENCY_S)
        pathlib.Path(path).write_text(json.dumps(
            {"ts": at[0], "seq": seq, "frames": [{"seq": seq, "frame": frame}]}),
            encoding="utf-8")
        relay.poll()
        client.queue.clear()
    snap = relay.snapshot()
    assert snap["reaching"]["verdict"] == FOLLOWING, snap["reaching"]["verdict"]
    assert snap["reaching"]["body"] is True
    assert "will not follow" not in snap["reaching"]["why"]
