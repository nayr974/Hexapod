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
 store.append("runs", {"run_id": "r1", "session_id": "reachy", "state": "FINAL",
                       "ttft_ms": 940, "total_ms": 2100, "gate": "admit"}, writer="c1-look")
 store.append("ledger", {"source": "perception", "json": {"event": "gist_call", "ms": 210}}, writer="c1-look")
 store.append("ledger", {"source": "perception", "json": {"event": "sev_call", "ms": 88}}, writer="c1-look")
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
     _res.arm_curiosity(store, now=_now, faculty=_f, arm_id=_id,
                        question=f"what the lamp is for ({_f})",
                        watch_terms=["lamp"], refractory_s=60.0)
 _res.arm_curiosity(store, now=_now, faculty="loom", arm_id="loom-old",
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
mount_console(app, store=store, token=TOKEN, session_id="reachy", bus=bus)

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
