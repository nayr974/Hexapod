#!/usr/bin/env python3
"""Task 38 E.4: every new check, run once against input that must fail it.

CLAUDE.md: "A check is seen to fail before it is trusted." Six of the cases
below go further and break the shipped code on purpose -- the rewind branch,
the lossy push, the schema gate -- because those three are not assertions about
a frame, they are assertions about what the module cannot do, and the only
honest way to show one is to do it.

    uv run --no-sync python bench/38/gx10-1/partE/e4_seen_to_fail.py

Output: bench/38/gx10-1/partE/e4-seen-to-fail.txt (this file's stdout).
"""

from __future__ import annotations

import json
import logging
import pathlib
import sys
import tempfile

import jsonschema
from brain.body import v2
from brain.body.gaze_relay import (
    DEFAULT_TARGET_TTL_MS,
    MAX_FRAMES_PER_POLL,
    GazeRelay,
    check_gaze_frame,
    target_ttl_ms,
)
from brain.body.hub import Hub
from perception import gaze as pgaze

REPO = pathlib.Path(__file__).resolve().parents[4]
SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8"))
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)
logging.basicConfig(stream=sys.stdout, level=logging.INFO,
                    format="      LOG %(levelname)s %(message)s")

NOW = 1_800_000_000.0
TS = "2026-09-14T11:00:00.000Z"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="e4-seen-to-fail-"))


def head(title: str) -> None:
    print(f"\n=== {title}\n" + "-" * 72)


def doc(path, *, ts, seq, frames) -> None:
    pathlib.Path(path).write_text(json.dumps({"ts": ts, "seq": seq, "frames": frames}))


def good_target(seq_yaw: float = 1.0, ttl: int = DEFAULT_TARGET_TTL_MS) -> dict:
    return v2.build_gaze_target(yaw_deg=seq_yaw, pitch_deg=0.0, frame_ts=TS,
                                ttl_ms=ttl, ts=TS, track_id=7)


def relay(path, **kw) -> GazeRelay:
    return GazeRelay(Hub(), session_id="reachy", path=path, clock=lambda: NOW, **kw)


# ---------------------------------------------------------------- 1. the gate
head("1. check_gaze_frame: every rule, against a frame that must fail it")
BAD = [
    ("both target and hold", {"type": "gaze", "ts": TS, "frame_ts": TS, "ttl_ms": 400,
                              "target": {"yaw_deg": 1.0, "pitch_deg": 0.0},
                              "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}}),
    ("neither target nor hold", {"type": "gaze", "ts": TS, "ttl_ms": 400}),
    ("ts with no milliseconds", {"type": "gaze", "ts": "2026-09-14T11:00:00Z",
                                 "target": None}),
    ("ts as epoch seconds", {"type": "gaze", "ts": NOW, "target": None}),
    ("target without frame_ts", {"type": "gaze", "ts": TS, "ttl_ms": 400,
                                 "target": {"yaw_deg": 1.0, "pitch_deg": 0.0}}),
    ("target without ttl_ms", {"type": "gaze", "ts": TS, "frame_ts": TS,
                               "target": {"yaw_deg": 1.0, "pitch_deg": 0.0}}),
    ("yaw that is not a number", {"type": "gaze", "ts": TS, "frame_ts": TS,
                                  "ttl_ms": 400,
                                  "target": {"yaw_deg": "left", "pitch_deg": 0.0}}),
    ("hold without ttl_ms", {"type": "gaze", "ts": TS,
                             "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}}),
    ("image off the frame", {"type": "gaze", "ts": TS, "target": None,
                             "image": {"x": 1.4, "y": 0.1, "w": 0.1, "h": 0.1}}),
    ("confidence over one", {"type": "gaze", "ts": TS, "target": None,
                             "confidence": 1.4}),
    ("track_id that is a string", {"type": "gaze", "ts": TS, "target": None,
                                   "track_id": "seven"}),
    ("a frame that is not gaze", v2.build_session_reset("daily")),
    ("not an object at all", ["gaze"]),
]
for why, frame in BAD:
    fault = check_gaze_frame(frame)
    try:
        VALIDATOR.validate(frame)
        schema = "ACCEPTED (!)"
    except (jsonschema.ValidationError, jsonschema.SchemaError) as exc:
        schema = f"refused ({str(exc).splitlines()[0][:44]})"
    except Exception as exc:                                    # noqa: BLE001
        schema = f"refused ({type(exc).__name__})"
    print(f"  {why:<28} gate: {str(fault)[:54]:<56} schema: {schema}")

head("1b. and the producer's REAL frames pass both gates")
for name, frame in [
    ("target", good_target()),
    ("release", v2.build_gaze_release(ts=TS)),
    ("hold", v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=120000, ts=TS)),
    ("hold release", v2.build_gaze_hold_release(ts=TS)),
]:
    VALIDATOR.validate(frame)
    print(f"  {name:<14} gate: {check_gaze_frame(frame)}   schema: accepted")

# ------------------------------------------------------------ 2. the staleness
head("2. the staleness horizon, on both sides of the line")
path = TMP / "stale.json"
for age_ms, expect in ((DEFAULT_TARGET_TTL_MS - 1, "relayed"),
                       (DEFAULT_TARGET_TTL_MS + 1, "refused")):
    doc(path, ts=NOW - age_ms / 1000.0, seq=1,
        frames=[{"seq": 1, "frame": good_target()}])
    r = relay(path)
    pushed = r.poll()
    print(f"  {age_ms:>4} ms old -> pushed {pushed}, stale {r.counters.stale} "
          f"({expect}; horizon {r.horizon_ms} ms)")

head("2b. the trap: a HOLD's ttl_ms read as a staleness horizon")
hold = v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=pgaze.HOLD_TTL_MS, ts=TS)
doc(path, ts=NOW - 1.0, seq=1, frames=[{"seq": 1, "frame": hold}])
r = relay(path)
print(f"  a 1.0 s old hold document -> pushed {r.poll()}, stale {r.counters.stale}, "
      f"horizon {r.horizon_ms} ms")
print(f"  had the horizon been read off the hold instead: {pgaze.HOLD_TTL_MS} ms, "
      f"so a document {pgaze.HOLD_TTL_MS/1000:.0f} s stale would have been relayed")
print(f"  target_ttl_ms([hold]) = {target_ttl_ms([{'seq': 1, 'frame': hold}])} "
      "(None: a hold carries no staleness horizon)")

# ------------------------------------------------------- 3. the document shape
head("3. a document that is not the producer's, refused whole")
for why, blob in [
    ("not JSON", b"{not json"),
    ("no frames key", b'{"ts": 1800000000.0, "seq": 1}'),
    ("an ISO envelope ts", b'{"ts": "' + TS.encode() + b'", "seq": 1, "frames": []}'),
    ("frames out of seq order",
     b'{"ts": 1800000000.0, "seq": 2, "frames": [{"seq": 2}, {"seq": 1}]}'),
    ("seq that is not its newest frame's",
     b'{"ts": 1800000000.0, "seq": 5, "frames": [{"seq": 1, "frame": {}}]}'),
]:
    path.write_bytes(blob)
    r = relay(path)
    r.poll()
    print(f"  {why:<34} refused: {r.last_refusal:<12} {r.last_error}")

head("3b. and an absent document is refused SILENTLY and counted")
r = relay(TMP / "never-written.json")
for _ in range(5):
    r.poll()
print(f"  five polls -> absent {r.counters.absent}, pushed {r.counters.pushed}, "
      f"documents {r.counters.documents}, last_error {r.counters.polls and r.last_error}")

# --------------------------------------------------------------- 4. the cursor
head("4. the gap, the bound, and the backlog")
path = TMP / "cursor.json"
r = relay(path)
doc(path, ts=NOW, seq=2, frames=[{"seq": 1, "frame": good_target()},
                                 {"seq": 2, "frame": good_target()}])
r.poll()
doc(path, ts=NOW, seq=9, frames=[{"seq": 8, "frame": good_target()},
                                 {"seq": 9, "frame": good_target()}])
r.poll()
print(f"  seq 2 -> seq 8: gaps {r.counters.gaps}, gap_frames {r.counters.gap_frames} "
      "(seq 3..7 were written and never seen)")

frames = [{"seq": i, "frame": good_target(float(i))} for i in range(1, 41)]
doc(path, ts=NOW, seq=1, frames=[{"seq": 1, "frame": good_target()}])
r2 = relay(path)
r2.poll()
doc(path, ts=NOW, seq=40, frames=frames)
print(f"  a 40-frame document -> pushed {r2.poll()} (bound {MAX_FRAMES_PER_POLL}), "
      f"over_bound {r2.counters.over_bound}")

# ------------------------------------------ 5. the rewind, with the branch off
head("5. a producer restart, with the rewind branch DISABLED (the 'before')")
path = TMP / "rewind.json"
doc(path, ts=NOW, seq=400, frames=[{"seq": 400, "frame": good_target()}])
broken = relay(path)
broken._join_at_newest = lambda *a, **k: None          # the branch, removed
broken.poll()
before_cursor = broken.cursor
doc(path, ts=NOW, seq=1, frames=[{"seq": 1, "frame": good_target()}])
silent = sum(broken.poll() for _ in range(10))
print(f"  without the branch: cursor {before_cursor} -> {broken.cursor}, "
      f"ten polls pushed {silent} frames. THE FEED IS DEAD AND NOTHING SAYS SO.")

fixed = relay(path)
doc(path, ts=NOW, seq=400, frames=[{"seq": 400, "frame": good_target()}])
fixed.poll()
doc(path, ts=NOW, seq=1, frames=[{"seq": 1, "frame": good_target()}])
print(f"  with it:            pushed {fixed.poll()}, rewinds {fixed.counters.rewinds}, "
      f"cursor {fixed.cursor}")

# ------------------------------------------- 6. the overflow abort, both ways
head("6. THE DANGEROUS ONE: the same backlog through the two broadcasts")
frame = good_target()
for name, send in (("hub.broadcast (the WRONG call)", "broadcast"),
                   ("hub.broadcast_robot (this relay's)", "broadcast_robot")):
    hub = Hub()
    aborts: list = []
    hub.on_robot_overflow = lambda *a: aborts.append(a)
    client = hub.register("reachy", "robot")
    for _ in range(client.maxsize):
        client.queue.append({"type": "filler"})
    getattr(hub, send)("reachy", frame)
    print(f"  {name:<36} overflow latched: {client.overflowed!s:<5} "
          f"run aborted: {bool(aborts)}")
print("  `aborts` non-empty is `engine.on_robot_overflow`: the active run is")
print("  aborted with reason robot-overflow. On the live brain that is Ryan's reply.")

# ------------------------------------- 7. the schema gate that can be a no-op
head("7. jsonschema is a DEV dependency: what the second gate is worth alone")
bad = {"type": "gaze", "ts": TS, "frame_ts": TS, "ttl_ms": 400,
       "target": {"yaw_deg": 1.0, "pitch_deg": 0.0},
       "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}}
try:
    v2.validate_out(bad)
    print("  with jsonschema installed: ACCEPTED (!)")
except Exception as exc:                                        # noqa: BLE001
    print(f"  with jsonschema installed: refused ({str(exc)[:60]})")
real_validate = v2.validate_out
v2.validate_out = lambda frame: None        # a brain WITHOUT the dev dependency
path = TMP / "noschema.json"
doc(path, ts=NOW, seq=1, frames=[{"seq": 1, "frame": bad}])
r = relay(path)
pushed = r.poll()
v2.validate_out = real_validate
print("  with it absent:            v2.validate_out returns None, looking at nothing")
print(f"  ...and the relay still pushed {pushed} frames "
      f"(refused_shape {r.counters.refused_shape}) -- the structural gate is why")

# ------------------------------------------------- 8. the AST guard, seen red
head("8. the AST guards, seen to fail on code that must fail them")
import ast

source = (REPO / "brain" / "src" / "brain" / "body" / "gaze_relay.py").read_text()


def reached(text: str) -> set[str]:
    return {n.attr for n in ast.walk(ast.parse(text))
            if isinstance(n, ast.Attribute) and n.attr.startswith("broadcast")}


print(f"  as shipped:                       {sorted(reached(source))}")
tampered = source.replace("self.hub.broadcast_robot(self.session_id, frame)",
                          "self.hub.broadcast(self.session_id, frame)")
print(f"  with the aborting call put back:  {sorted(reached(tampered))} "
      "<- the test goes red here")
threaded = source.replace("import asyncio", "import asyncio\nimport threading")
imports = set()
for node in ast.walk(ast.parse(threaded)):
    if isinstance(node, ast.Import):
        imports.update(a.name for a in node.names)
print(f"  with `import threading` added:    threading in imports: "
      f"{'threading' in imports} <- the no-thread test goes red here")

print("\nDONE. Every check above was run against input that must fail it.")
