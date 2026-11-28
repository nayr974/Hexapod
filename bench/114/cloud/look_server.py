"""A throwaway brain serving /console/ on loopback, for looking at task 114.

Copied from bench/112/gx10-2/c6_server.py (task 112's harness) with two
changes: the emit hook takes a JSON body, so a `frame` event can carry the
`type` and `trigger` the pulses read, and `C1_SEED=0` serves an EMPTY store.
The original docstring follows.

A throwaway brain serving /console/ on loopback, for looking at C.1.

Its own temp store, its own token, 127.0.0.1 only -- never 0.0.0.0, and it
never opens the live store. The store is seeded UNTIDY on purpose: some map
fields sourced and some absent, because a map that is all-sourced or all-absent
is exactly where a wrong renderer and a right one agree.
"""
from __future__ import annotations
import datetime as dt, json, os, pathlib, sys, tempfile
from brain.store import Store
from brain.console import mount_console
from brain.console.events import EventBus
from fastapi import FastAPI, Request
import uvicorn

TOKEN = "c1-local-look-not-a-secret"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 18793
now = dt.datetime.now(dt.UTC)
iso = lambda d=0.0: (now - dt.timedelta(seconds=d)).isoformat(timespec="milliseconds").replace("+00:00", "Z")

d = pathlib.Path(tempfile.mkdtemp(prefix="c1-look-"))
store = Store.open(d / "look.db").__enter__()
store.day_boundary(writer="c1-look", session_id="reachy")

def state(key, payload):
    store.set("state", key, {"json": payload}, writer="c1-look")

SEED = os.environ.get("C1_SEED", "1") != "0"
if SEED:
 # SOURCED: mood, rest, rhythm, becoming, room, the runs, a gist call.
 state("mind.mood", {"valence": 0.34, "arousal": -0.12, "suggested_emotion": "curious", "ts": iso(20)})
 state("mind.drives", {"levels": {"company": 0.41, "novelty": 0.68, "rest": 0.22}, "ts": iso(30)})
 state("mind.rest_beats", {"resting": False, "at": iso(900), "ts": iso(900)})
 state("mind.rhythm_now", {"cell": "wed-14", "ts": iso(60)})
 state("mind.becoming", {"date": now.date().isoformat(), "ts": iso(4000)})
 state("mind.episodic", {"count": 37, "ts": iso(4000)})
 state("room_now", {"n_present": 1, "camera_ok": True, "ts": iso(4)})
 state("mute", {"muted": True, "ts": iso(66000)})
 # BRIEF 655: the body's own status row, in the shape `telemetry._note_readings`
 # writes it from contract 3.10's example (body 0.8.30).
 state("body_status", {"at": now.timestamp() - 3, "ts": iso(3), "app_version": "0.8.30",
     "motors": {"source": "daemon_log", "connected": True, "errors": {"right_antenna": ["Overheating Error"]},
                "reports": 412, "lines": 530, "connects": 1, "stream_errors": 0, "last_stream_error": None},
     "head_follow": {"available": True, "episodes": 2, "active": False, "last_gap_deg": 1.2, "worst_gap_deg": 31.0},
     "send_limiter": {"relative_yaw": {"episodes": 9, "active": False}},
     "body_follow": {"bound": True, "turns": 14, "fires": 3, "resets": 20, "turning": False,
                     "stable_for_s": 4.1, "reads_failed": 0},
     "touch": {"enabled": True, "samples": 90211, "spikes": 3, "frames_sent": 6},
     "emotion": {"last_tag": "happy", "applied": 41, "cleared": 2},
     "eyes": {"state": "ok", "last_rgb": [0, 80, 255], "last_emotion": "happy"},
     "tone": {"plays": 118, "last": {"bank": "ack", "variant": 2, "of": 4}}})
 store.append("runs", {"run_id": "r1", "session_id": "reachy", "state": "FINAL",
                       "ttft_ms": 940, "total_ms": 2100, "gate": "admit"}, writer="c1-look")
 store.append("ledger", {"source": "perception", "json": {"event": "gist_call", "ms": 210}}, writer="c1-look")
 store.append("ledger", {"source": "perception", "json": {"event": "sev_call", "ms": 88}}, writer="c1-look")
 # 649 slice 3: rows for the cards that ask the ledger BY EVENT, each in the
 # shape its writer gives it (the writer is named on the card's own comment in
 # console/index.html), under a run of the body's pose rows, which is what the
 # gate trace used to drown in.
 def gw(payload):
     store.append("ledger", {"source": "gateway", "json": payload}, writer="c1-look")
 # A gate row as `turn/gates.py:_record` writes it: `gate` is the deciding
 # VERDICT (`decision.which`, `<gate>:<word>`), `reason` its prose, `trace`
 # each gate's verdict in order (a live drop, gx10-1 2026-11-26).
 gw({"kind": "gate", "session_id": "reachy", "speaker": None, "trigger": "voice", "admit": False,
     "gate": "addressing:nobody-visible", "reason": "not addressed to the robot; stored as overheard",
     "trace": ["rest:awake", "addressing:nobody-visible"],
     "modes": {"rest": "enforce", "floor": "shadow", "addressing": "enforce"}, "detail": {},
     "rest": {"w": 0.8, "resting": False}, "ms": 1.2})
 gw({"event": "turn_dropped", "session_id": "reachy", "reason": "addressing", "phase_idle": True,
     "text_chars": 31, "text_words": 6, "trigger": "voice", "via": None, "run_id": "rdrop1"})
 gw({"event": "body.doa", "session_id": "reachy", "doa_deg": 32.0, "doa_confidence": 0.7,
     "head_yaw_deg": -8.0, "head_yaw_source": "measured"})
 gw({"event": "body.touch", "session_id": "reachy", "sensor": "head", "touched": True, "held_ms": None})
 gw({"event": "body.gesture", "session_id": "reachy", "gesture": "double_tap", "fired": True,
     "suppressed": "", "gap_s": 0.31, "muted": True})
 gw({"event": "body.emotion", "run_id": "r1", "session_id": "reachy", "sent": 2,
     "tags": ["happy", "curious"], "mapped": 0, "dropped": 0, "capped": 0, "anchored": 2,
     "immediate": 0, "alpha": 1.0})
 gw({"event": "body.sfx", "session_id": "reachy", "run_id": "r1", "bank": "ack", "variant": None,
     "stop": False, "frame_ts": iso(40)})
 gw({"event": "body.sfx_suppressed", "session_id": "reachy", "run_id": "r2", "bank": "ack",
     "suppressed": "speaking", "clobbered_run": None})
 gw({"event": "recall", "run_id": "r1", "session_id": "reachy", "hits": 3,
     "legs": ["vec", "turns_fts", "ledger_fts"], "reason": "", "truncated": False, "chars": 412,
     "embed_ms": 5.9, "query_ms": 1.1, "total_ms": 7.0, "deadline_s": 0.4})
 gw({"event": "recall", "run_id": "r2", "session_id": "reachy", "hits": 0, "legs": ["turns_fts"],
     "reason": "short", "truncated": False, "chars": 0, "embed_ms": 0.0, "query_ms": 0.3,
     "total_ms": 0.3, "deadline_s": 0.4})
 store.append("ledger", {"source": "mood", "json": {
     "event": "mood.exchange", "run_ids": ["r1"], "covers": 1, "ms": 420, "tier": "b",
     "outcome": "appraised", "landed": "liked", "strength": 1, "feeling": "happy",
     "cause": "someone:thanked it", "pushed": True, "dv": 0.04, "da": 0.02, "trace": 0.3}},
     writer="c1-look")
 store.append("ledger", {"source": "social", "json": {
     "event": "social.openness", "openness": "engaged", "from": "available", "why": "focus",
     "policy": "follow", "interruptible": "open"}}, writer="c1-look")
 for i in range(60):
     gw({"event": "body.pose", "session_id": "reachy", "moving": bool(i % 2), "edge": "moving"})
 store.set("entities", "anon:1", {"kind": "person", "label": "someone", "source": "head"}, writer="c1-look")
 # C.3: a mood series and a run series with real shape, so the sparklines have
 # something to draw that is not a straight line. `mood` ledger rows carry `v`
 # and `a`; run rows carry ttft_ms and total_ms on their terminal row.
 import math as _math
 for i in range(120):
     store.append("ledger", {"source": "mood", "json": {
         "event": "mood_tick",
         "v": round(0.35 * _math.sin(i / 9.0) + 0.1 * _math.sin(i / 2.3), 3),
         "a": round(0.5 + 0.28 * _math.sin(i / 6.0 + 1.0), 3)}},
         writer="c1-look")
 for i in range(40):
     store.append("runs", {"run_id": f"r{i}", "session_id": "reachy",
                           "state": "FINAL" if i % 9 else "ERROR",
                           "ttft_ms": 700 + int(320 * _math.sin(i / 4.0)) + (i % 5) * 40,
                           "total_ms": 1800 + int(900 * _math.sin(i / 3.0)) + (i % 7) * 90,
                           "gate": "admit"}, writer="c1-look")
 # C.5: a rhythm baseline built by CALLING THE WRITER, three weekdays only, so
 # the weekend class stays unfolded and the hatched cells have something to be.
 import datetime as _dtm
 from mind import rhythm as _rh
 _bl = _rh.empty_baseline()
 for _day in range(3):
     _date = _dtm.date(2026, 9, 21) + _dtm.timedelta(days=_day)
     _b = _dtm.datetime(_date.year, _date.month, _date.day, 17, 0,
                        tzinfo=_dtm.UTC).timestamp()
     _cells = _rh.day_cells([_rh.Sample(ts=_b + i * 600, present=(i % 4 != 0),
                                        camera_ok=True) for i in range(18)],
                            heard_at=[_b + 120.0])
     _bl = _rh.fold_day(_bl, _date.isoformat(), _cells, now=_b + 3600.0)
 state("mind.rhythm_baseline", _bl)
 state("mind.rhythm_now", {"cell": _rh.cell_key(now.timestamp()),
                           "confidence": "coarse",
                           "deviations": [{"kind": "presence", "cell": "wkdy:10"}],
                           "ts": iso(5)})
 # C.2: a mint row for the seeded person, so the "why this pid" panel has
 # something to answer with.
 store.append("ledger", {"source": "perception", "json": {
     "event": "person.minted", "at": iso(300), "key": "anon:1", "pid": "1",
     "best_cos": 0.31, "best_pid": "def456", "best_was_live": True,
     "live_pids": 1, "reason": "theta", "theta": 0.48,
     "status": "identifying", "motion_validated": False}}, writer="c1-look")
 # ...and a SECOND person with no mint row at all: a pid minted before the
 # instrument landed, which is every pid in the live store today.
 store.set("entities", "anon:2", {"kind": "person", "label": "someone else",
                                  "source": "head"}, writer="c1-look")
 # C.6: the curiosity census, every row BY CALLING THE WRITER. Untidy on
 # purpose: a plain slug beginning with a faculty's name but not its prefix, an
 # arm aged past the day boundary, and NO preoccupation arm, so one bucket with
 # a writer sits at 0 beside two with no writer at all -- which is exactly where
 # a card that draws a 0 for "no writer" and one that draws nothing part.
 from mind import curiosity as _cur
 from mind import residents as _res
 from mind import reverie as _rev
 _now = now.timestamp()
 _cur.add(store, "why does the hallway lamp flicker when the kettle runs", now=_now)
 _cur.add(store, "looming deadlines in the calendar", now=_now)
 for _f, _id in (("loom", "loom-1a"), ("reverie", "reverie-2b"), ("reverie", "reverie-4d")):
     _res.arm_curiosity(store, now=_now, faculty=_f, kind=_f, arm_id=_id,
                        question=f"what the lamp is for ({_f})",
                        watch_terms=["lamp"], refractory_s=60.0)
 _res.arm_curiosity(store, now=_now, faculty="loom", kind="loom", arm_id="loom-old",
                    question="an older question", watch_terms=["kettle"],
                    refractory_s=60.0)
 _stamp = (now - __import__("datetime").timedelta(days=3)).isoformat(
     timespec="milliseconds").replace("+00:00", "Z")
 store._conn.execute("UPDATE state SET ts=?, updated_at=? WHERE key=?",
                     (_stamp, _stamp, "curiosity.loom-old"))
 store._conn.commit()
 _rev.nightly(store, None, now.date())
 store.set("entities", "obj:mug", {"kind": "object", "label": "mug", "x": 1.2, "y": 0.3, "frame": "map", "source": "head"}, writer="c1-look")

app = FastAPI()
bus = EventBus()

# ---------------------------------------------------------------- task 114 D
# LOOK_CAMERA=1: a live camera for the strip and the radar, and an engine for
# the chat panel. The frame is a JPEG made by make_frame.mjs; faces.json is
# rewritten every 0.25 s with two boxes drifting over the two faces in it (the
# document the Pi reads, in the shape `api.read_faces_feed` checks); the head
# pose is written by its real writer, `BodyTelemetry.pose`, sweeping +-25 deg;
# and the engine writes real `turns` rows and publishes a streamed reply
# through this bus, so the panel is exercised on the real SSE path.
CAMERA = os.environ.get("LOOK_CAMERA", "0") == "1"
extra = {}
if CAMERA:
    import asyncio, math as _m, threading, time as _t
    from brain.body.telemetry import BodyTelemetry
    from brain.row_keys import (ROOM_OBJECTS, ROOM_ROSTER, ROOM_STATE_KEY, ROSTER_HEAD_YAW_DEG,
                                ROSTER_POSE_AGE_S, ROSTER_YAW_DEG, ROSTER_YAW_FRAME)
    cam = d / "cam"; cam.mkdir()
    frame = cam / "frame.jpg"
    frame.write_bytes(pathlib.Path(os.environ["LOOK_FRAME"]).read_bytes())
    faces = cam / "faces.json"
    tele = BodyTelemetry(store)
    state("room_now", {"ts": iso(0), "n_present": 1, "camera_ok": True, ROOM_ROSTER: [
        {"key": "anon:1", "pid": "1", "identity": None, "in_view": True, "status": "identifying",
         ROSTER_YAW_DEG: 18.0, ROSTER_YAW_FRAME: "body", ROSTER_HEAD_YAW_DEG: 10.0,
         ROSTER_POSE_AGE_S: 0.1},
        {"key": "anon:2", "pid": "2", "identity": None, "in_view": False, "status": "lost"}],
        ROOM_OBJECTS: [
        {"key": "obj:mug", "label": "mug", "confidence": 0.9, "bearing_rad": -0.3,
         ROSTER_YAW_DEG: 27.2, ROSTER_YAW_FRAME: "body", ROSTER_HEAD_YAW_DEG: 10.0,
         ROSTER_POSE_AGE_S: 0.2}]})
    store.set("entities", "obj:shelf", {"kind": "object", "label": "shelf", "yaw": 0.4,
              "body_yaw_deg": -70.0, "yaw_frame": "body", "head_yaw_deg": -47.0,
              "pose_age_s": 0.3}, writer="c1-look")
    store.set("entities", "obj:door", {"kind": "object", "label": "door", "yaw": 0.1,
              "body_yaw_deg": 150.0, "yaw_frame": "body", "head_yaw_deg": 60.0,
              "pose_age_s": 0.3}, writer="c1-look")

    def camera_loop():
        t0 = _t.time()
        while True:
            t = _t.time() - t0
            dx = 12 * _m.sin(t / 2.0)
            doc = {"ts": _t.time(), "camera": "new", "frame": {"w": 1280, "h": 720}, "faces": [
                {"track_id": 1, "status": "identifying", "label": None, "pid": "1",
                 "attentive": True, "bbox": [410 + dx, 190, 140, 176],
                 "landmarks": [[450 + dx, 250], [510 + dx, 250], [480 + dx, 285],
                               [455 + dx, 320], [505 + dx, 320]]},
                {"track_id": 2, "status": "confirmed", "label": "someone else", "pid": "2",
                 "attentive": False, "bbox": [780 - dx, 240, 110, 140], "landmarks": []}]}
            tmp = cam / "faces.tmp"
            tmp.write_text(json.dumps(doc)); tmp.replace(faces)
            if int(t * 4) % 8 == 0:
                os.utime(frame, None)
                tele.pose({"yaw_deg": round(25 * _m.sin(t / 6.0), 2), "pitch_deg": -4.0,
                           "moving": False})
            _t.sleep(0.25)
    threading.Thread(target=camera_loop, daemon=True).start()

    class LookEngine:
        """Writes the two turn rows and streams the reply, as a run would."""
        n = 0
        async def submit(self, turn):
            from brain.turn.states import Admission
            LookEngine.n += 1
            run_id = f"look-run-{LookEngine.n}"
            store.append("turns", {"session_id": "reachy", "role": "user", "text": turn.text,
                                   "source": "web", "run_id": run_id}, writer="c1-look")
            async def reply():
                words = ("I can see a mug on the desk and someone by the shelf.").split(" ")
                for i, w in enumerate(words):
                    await asyncio.sleep(0.12)
                    bus.publish("assistant_delta", {"type": "assistant_delta", "run_id": run_id,
                                                    "seq": i, "text": w + " "})
                store.append("turns", {"session_id": "reachy", "role": "assistant",
                                       "text": " ".join(words), "run_id": run_id,
                                       "speech_outcome": "spoken"}, writer="c1-look")
                bus.publish("run_state", {"type": "run_state", "run_id": run_id, "state": "FINAL"})
            asyncio.get_running_loop().create_task(reply())
            return run_id, Admission.RUN_NOW
    extra = {"frame_path": frame, "faces_path": faces, "engine": LookEngine()}

mount_console(app, store=store, token=TOKEN, session_id="reachy", bus=bus, **extra)

#: A local-only hook so the look harness can make the brain publish a real SSE
#: event and watch which node flashes. It exists only in this throwaway server;
#: the real brain publishes these from the turn path and the frame tap.
@app.post("/look/emit/{name}")
async def emit(name: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        body = None
    bus.publish(name, body if isinstance(body, dict) else {"look": True})
    return {"published": name, "counts": bus.counts}
print(f"serving http://127.0.0.1:{PORT}/console/ from {d}", flush=True)
uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
