"""BRIEF 386: the head keeps his last bearing while the room holds him.

The 11-07 evening read: with asides fixed, every look-away of 3 s or more was
his face lost on his bearing followed by the Pi's release to centre about 7 s
later (perception's release, the body's 5 s `FACE_LOST_DELAY_S` decay, the
drift home) -- 8 departures, 504 s, `person.leave` 10 to 45 s after -- and the
worst non-departure (11-06 23:28:15-43Z) was his face re-keying to a new track
that `Follow(id:Ryan)` passed no frames of. Decision 151: he is present until
the room expires him.

Brain only: the TTL is kept from the brain by sending his last bearing at the
synthetic cadence, so the body is never released; no Pi change.

Every arm below was run against origin/main (62a75685) before the change and
failed there.
"""

from __future__ import annotations

import datetime as dt
import random
import time

import pytest
from body.motion.gaze import GazeConsumer
from brain.body import gaze_policy as gp
from brain.body.gaze_policy import Follow, GazePolicyDriver
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import binder

from body import frames as bframes
from brain import row_keys
from perception import track as track_mod

WHO = "id:Ryan"
NAME = "Ryan"
HIS_YAW = 38.0
HIS_PITCH = -4.0
DT = 1.0 / 30.0                    # the relay's poll, `gaze_relay.POLL_HZ`
TTL_S = gp.SYNTH_TTL_MS / 1000.0   # perception's 400 ms, the body's release
NEW_KEY = "anon:e3ee48"


def _iso(at: float) -> str:
    return bframes.iso_ms(dt.datetime.fromtimestamp(at, dt.UTC))


def face(at: float, *, yaw: float = HIS_YAW, who: str = WHO,
         label: str | None = NAME) -> dict:
    ts = _iso(at)
    return {"type": "gaze", "ts": ts, "frame_ts": ts,
            "target": {"yaw_deg": yaw, "pitch_deg": HIS_PITCH},
            "ttl_ms": gp.SYNTH_TTL_MS, "track_id": 6, "label": label,
            "who": who, "confidence": 0.9}


def release(at: float) -> dict:
    """Contract 4.10.2, as perception's `build_release` writes it."""
    return {"type": "gaze", "ts": _iso(at), "target": None}


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Body:
    """The Pi's half, real: the frame applier and the gaze consumer."""

    def __init__(self) -> None:
        self.state = bframes.BodyState()
        self.consumer = GazeConsumer(self.state)
        #: Times the consumer let go of a target -- a release frame or the
        #: TTL lapsing, both of which enter the WAITING decay to centre.
        self.released = 0
        self._had = False

    def take(self, frame: dict | None) -> None:
        if frame is not None:
            assert bframes.apply(self.state, frame) is True
            self.consumer.note_frame(frame)

    def tick(self, at: float) -> None:
        self.consumer.tick(_iso(at))
        held = self.state.target is not None
        if self._had and not held:
            self.released += 1
        self._had = held


def driver(room: dict | None = None, **kw) -> GazePolicyDriver:
    """`Follow(id:Ryan)` with the room seam reading `room["state"]`."""
    seam = None if room is None else (lambda who, since, at: room["state"])
    return GazePolicyDriver(Follow(WHO), rng=random.Random(5), at=0.0,
                            rest=lambda: (0.0, False), room_hold=seam, **kw)


def run(d: GazePolicyDriver, body: Body, t0: float, t1: float, *,
        faces=None, pushes: list | None = None, frames: list | None = None) -> float:
    """Poll from `t0` to `t1`: perception's frames first, then the tick --
    `GazeRelay.poll`'s order. `faces(t)` gives the frames perception has."""
    t = t0
    while t < t1:
        for frame in (faces(t) if faces else ()):
            out = d.on_frame(frame, t)
            if frames is not None:
                frames.append((t, frame, out))
            body.take(out)
            if out is not None and pushes is not None:
                pushes.append((t, out))
        out = d.tick(t)
        body.take(out)
        if out is not None and pushes is not None:
            pushes.append((t, out))
        body.tick(t)
        t += DT
    return t


def _his_face_then_lost(d: GazePolicyDriver, body: Body, t0: float):
    """His face for 3 s, then perception's release, once, on the edge."""
    t = run(d, body, t0, t0 + 3.0, faces=lambda t: [face(t)])
    lost_at = t
    out = d.on_frame(release(t), t)
    body.take(out)
    body.tick(t)
    return lost_at, out


# ============================== (1) a lost face with him present keeps it


@pytest.mark.parametrize("asides", [False, True], ids=["still", "with-asides"])
def test_A_LOST_FACE_WITH_HIM_IN_THE_ROOM_KEEPS_THE_TARGET_FOR_60_S(asides):
    """His face lost, the room holding him: for 60 s of ticks the body is
    never released -- no gap between targets reaches the TTL -- and while no
    aside is in flight the target is his last bearing. With the asides wired
    (the resting motion the policy allows) the body is still never released."""
    room = {"state": gp.ROOM_HOLDS}
    kw = {}
    if asides:
        kw = {"aside_band": lambda _f: (6.0, 12.0),
              "aside_dwell": social_rows.GLANCE_ASIDE_DWELL_S,
              "conversation": lambda: False}
    d = driver(room, **kw)
    body = Body()
    t0 = time.time()
    lost_at, out = _his_face_then_lost(d, body, t0)
    assert out is None, "perception's release reached the body"
    before = body.released
    pushes: list = []
    end = run(d, body, lost_at, lost_at + 60.0, pushes=pushes)
    assert body.released == before, "the body released the head inside 60 s"
    stamps = [lost_at] + [t for t, _ in pushes]
    assert max(b - a for a, b in zip(stamps, stamps[1:], strict=False)) < TTL_S
    assert end - stamps[-1] < TTL_S
    assert d.counts.held_after_loss == 1
    if asides:
        assert d.counts.asides >= 3, "the asides stopped during the hold"
    else:
        assert {round(f["target"]["yaw_deg"], 2) for _, f in pushes} == {HIS_YAW}
        assert {round(f["target"]["pitch_deg"], 2) for _, f in pushes} == {HIS_PITCH}
    assert d.counts.released_on_leave == d.counts.released_on_expiry == 0


def test_WITH_NO_ROOM_SEAM_THE_HEAD_IS_RELEASED_AS_BEFORE():
    """The way back: a driver with no room seam passes the release."""
    d = driver(None)
    body = Body()
    t0 = time.time()
    _, out = _his_face_then_lost(d, body, t0)
    assert out is not None
    assert d.counts.held_after_loss == 0


# ======================================== (2) `person.leave` releases it


def test_PERSON_LEAVE_RELEASES_IT():
    room = {"state": gp.ROOM_HOLDS}
    d = driver(room)
    body = Body()
    t0 = time.time()
    lost_at, _ = _his_face_then_lost(d, body, t0)
    t = run(d, body, lost_at, lost_at + 42.0)
    held = body.released
    room["state"] = gp.ROOM_LEFT
    pushes: list = []
    run(d, body, t, t + 30.0, pushes=pushes)
    assert all(pt - t <= gp.ROOM_RECHECK_S for pt, _ in pushes), \
        "the head was still held after person.leave"
    assert body.released == held + 1, "the body was not handed back"
    assert d.counts.released_on_leave == 1
    assert d.counts.held_after_loss == 1


def test_THE_LEAVE_SEAM_READS_PERCEPTIONS_ROW(store):
    """`Brain._gaze_room_hold` over a real store: held while the room has him;
    LEFT on a `person.leave` naming him written after his last face; not on
    one for somebody else, nor on one from before his last face."""
    from brain.app import Brain

    owner = type("Owner", (), {})()
    owner.store = store
    now = time.time()
    store.set("entities", WHO, {
        "kind": "person", "label": NAME, "last_seen": _iso(now - 5.0),
        "confidence": 0.9, "source": "head", "frame": "head_camera"},
        writer="perception")
    since = now - 5.0

    def leave(at: float, *, key: str, identity: str | None) -> None:
        store.append("ledger", {"source": social_rows.PERCEPTION_SOURCE, "json": {
            "event": row_keys.PERSON_LEAVE, "at": _iso(at), "key": key,
            "identity": identity}}, writer="perception")

    assert Brain._gaze_room_hold(owner, WHO, since, now) == gp.ROOM_HOLDS
    leave(now - 60.0, key=WHO, identity=NAME)             # an earlier visit
    leave(now - 1.0, key="anon:450ed9", identity=None)    # somebody else
    assert Brain._gaze_room_hold(owner, WHO, since, now) == gp.ROOM_HOLDS
    leave(now - 0.5, key=WHO, identity=NAME)
    assert Brain._gaze_room_hold(owner, WHO, since, now) == gp.ROOM_LEFT


# ===================================== (3) the room's expiry releases it


def test_THE_ROOMS_EXPIRY_RELEASES_IT():
    room = {"state": gp.ROOM_HOLDS}
    d = driver(room)
    body = Body()
    t0 = time.time()
    lost_at, _ = _his_face_then_lost(d, body, t0)
    t = run(d, body, lost_at, lost_at + 20.0)
    held = body.released
    room["state"] = gp.ROOM_EXPIRED
    pushes: list = []
    run(d, body, t, t + 10.0, pushes=pushes)
    assert all(pt - t <= gp.ROOM_RECHECK_S for pt, _ in pushes)
    assert body.released == held + 1
    assert d.counts.released_on_expiry == 1


def test_THE_EXPIRY_IS_383s_LINGER_TEST(store):
    """The room expires him by `binder.room_holds` -- `IDENTITY_LINGER_S`,
    perception's own constant -- and no timer of this brief's."""
    from brain.app import Brain

    owner = type("Owner", (), {})()
    owner.store = store
    now = time.time()

    def seen(ago_s: float) -> None:
        store.set("entities", WHO, {
            "kind": "person", "label": NAME, "last_seen": _iso(now - ago_s),
            "confidence": 0.0, "source": "head", "frame": "head_camera"},
            writer="perception")

    seen(track_mod.IDENTITY_LINGER_S - 5.0)
    assert Brain._gaze_room_hold(owner, WHO, now - 600.0, now) == gp.ROOM_HOLDS
    seen(track_mod.IDENTITY_LINGER_S + 5.0)
    assert Brain._gaze_room_hold(owner, WHO, now - 600.0, now) == gp.ROOM_EXPIRED
    assert binder.ROOM_IDENTITY_LINGER_S == track_mod.IDENTITY_LINGER_S


def test_A_ROOM_THAT_CANNOT_BE_READ_RELEASES_AND_SAYS_SO():
    room = {"state": None}
    d = driver(room)
    body = Body()
    _, out = _his_face_then_lost(d, body, time.time())
    assert out is not None, "an unreadable room held the head"
    assert d.counts.hold_room_unknown == 1
    assert d.counts.held_after_loss == 0


# =============================== (4) a re-keyed track is followed in one tick


def test_A_RE_KEYED_TRACK_IS_FOLLOWED_WITHIN_ONE_TICK(store):
    """His face re-keys to a new track. Before the room binds it the new key's
    frames are refused (it could be anybody); the first frame after the room
    binds it to him (`entities[key].merged_into`, through `Brain._gaze_bound`)
    passes, in the poll it arrives in, and the hold ends on it."""
    from brain.app import Brain

    owner = type("Owner", (), {})()
    owner.store = store
    d = driver({"state": gp.ROOM_HOLDS},
               bound=lambda key, who: Brain._gaze_bound(owner, key, who))
    body = Body()
    t0 = time.time()
    lost_at, _ = _his_face_then_lost(d, body, t0)
    t = run(d, body, lost_at, lost_at + 5.0)
    assert d.counts.held_after_loss == 1

    def new_track(at: float) -> list:
        return [face(at, yaw=41.0, who=NEW_KEY, label=None)]

    store.set("entities", NEW_KEY, {
        "kind": "person", "last_seen": _iso(t), "confidence": 0.8,
        "source": "head", "frame": "head_camera"}, writer="perception")
    frames: list = []
    t = run(d, body, t, t + 1.0, faces=new_track, frames=frames)
    assert all(out is None for _, _, out in frames), "an unbound key passed"
    store.set("entities", NEW_KEY, {
        "kind": "person", "last_seen": _iso(t), "confidence": 0.8,
        "source": "head", "frame": "head_camera", "merged_into": WHO},
        writer="perception")
    frames = []
    run(d, body, t, t + DT, faces=new_track, frames=frames)
    assert frames and frames[0][2] is not None, "the bound track was not followed"
    assert d.counts.rekeyed_followed == 1
    assert d.counts.hold_resumed == 1


def test_A_NEW_KEY_CARRYING_HIS_LABEL_IS_FOLLOWED_AT_ONCE():
    d = driver({"state": gp.ROOM_HOLDS})
    body = Body()
    lost_at, _ = _his_face_then_lost(d, body, time.time())
    t = run(d, body, lost_at, lost_at + 2.0)
    assert d.on_frame(face(t, yaw=40.0, who=NEW_KEY, label=NAME), t) is not None


def test_SOMEBODY_ELSES_FACE_IS_STILL_REFUSED():
    d = driver({"state": gp.ROOM_HOLDS}, bound=lambda key, who: False)
    body = Body()
    lost_at, _ = _his_face_then_lost(d, body, time.time())
    t = run(d, body, lost_at, lost_at + 2.0)
    assert d.on_frame(face(t, yaw=-20.0, who="anon:0ther", label=None), t) is None
    assert d.counts.rekeyed_followed == 0


# ========================================================== (5) the counts


def test_THE_COUNTS_ARE_ON_THE_RELAYS_HEALTH(tmp_path):
    room = {"state": gp.ROOM_HOLDS}
    d = driver(room)
    relay = GazeRelay(Hub(), session_id="reachy", path=tmp_path / "gaze.json",
                      clock=time.time, policy=d)
    body = Body()
    lost_at, _ = _his_face_then_lost(d, body, time.time())
    t = run(d, body, lost_at, lost_at + 5.0)
    room["state"] = gp.ROOM_LEFT
    run(d, body, t, t + 2.0)
    counts = relay.snapshot()["policy"]["counts"]
    assert counts["held_after_loss"] == 1
    assert counts["released_on_leave"] == 1
    for key in ("released_on_expiry", "hold_resumed", "hold_room_unknown",
                "rekeyed_followed"):
        assert counts[key] == 0, key


def test_THE_BRAIN_WIRES_BOTH_SEAMS():
    """`Brain.start` hands the driver the room and the re-key readers."""
    import inspect

    from brain.app import Brain

    source = inspect.getsource(Brain.start)
    assert "room_hold=self._gaze_room_hold" in source
    assert "bound=self._gaze_bound" in source
