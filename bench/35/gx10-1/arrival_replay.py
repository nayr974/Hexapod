#!/usr/bin/env python
"""Task 35 Part A.2's fixture: `arrival:<name>` on a recording, against a SEEDED gallery.

WHY THIS IS NOT `perception-tick --replay ... --assert-rules`. results 34: on
every recorded sequence the arrival wake is `cannot-assert`, because a replay's
gallery is empty -- `--replay` forces the log sink, the log sink has no `query`,
and `load_gallery(None)` returns `queried: false` by construction. No track can
reach `known`, no entity can carry a name, and the rule cannot be exercised at
all. **So the fixture seeds a gallery**, which is the one thing a replay of a
recording cannot do for itself.

WHAT IS SEEDED, AND WHERE THE VECTORS COME FROM. Pass 0 replays the sequence
with the deployed, empty gallery and harvests the anonymous ledger's biggest
bank -- the prototypes perception itself banked for the person in the
recording. Those vectors, under one label, ARE the seeded gallery for passes 1
and 2 (`entities` one person row with a `label` and a `face_person_id`, plus
its `face_prototypes` rows -- the exact two-query shape `gallery.load_gallery`
reads). Nothing comes from the live store: the bank is derived from the
recording, so the fixture is self-contained and deterministic, and the live
store stays read-only and untouched.

THE TWO PASSES ARE THE TWO SIDES OF RULES 7's 300 s CLAUSE.

    pass 1   t0 .. t0+125 s      "the first sighting"
             `identity_last_seen[<label>]` is seeded to t0 -- the robot saw him
             just before the recording starts, which is exactly the state the
             live model was in at 07:17Z when Ryan stepped out. He walks in six
             seconds later: inside 300 s, so NO WAKE.

    the absence  ~15 minutes of an empty room, on the room model's own empty
             tick (what `PersonsStage.update_stage` does when the tracker has
             nothing): the departure completes, `id:<label>` leaves, and the
             clock runs past `IDENTITY_LINGER_S` 600 and past
             `PERSON_ENTER_REFRACTORY_S` 600.

    pass 2   the same recording, both clocks offset, "the re-entry"
             ONE `arrival:<label>`, minted on the tick he becomes known.

Before task 35 Part A, pass 2 mints NOTHING: the sighting loop stamps
`identity_last_seen[label] = now` and `_maybe_arrival_wake`, two loops later in
the same `tick()`, reads its own stamp and measures an absence of zero seconds
against `REGREET_AFTER_SECONDS` 300 (results 34, "IT CAN NEVER FIRE").

THE RULES THIS SCRIPT KEEPS. The frames re-hash against the manifest before
anything runs. The store sink is the log sink, as `--replay` forces it, wrapped
only to add the read leg that carries the gallery; `persist=False`, so the
anonymous ledger is neither loaded from nor saved to anything -- the deployed
replay's behaviour, which gets it for free by having no `query` at all. The
faces feed and the frame snapshot are redirected beside the sequence and never
the live path (`tick.py:858-863`). Nothing here writes the store, the live
session or `bench/` beyond one JSON report.

    PERCEPTION_MODEL_DIR=/home/ryan/models/hexapod/31 PERCEPTION_STAGES=full \\
    /home/ryan/.local/bin/uv run \\
        --with nvidia-nvimgcodec-cu13==0.9.0.20 \\
        --with opencv-python-headless==5.0.0.93 \\
        --with tensorrt==11.3.0.99 --with cuda-python==13.4.1 \\
        python bench/35/gx10-1/arrival_replay.py
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import pathlib
import sys
import time
from typing import Any

import numpy as np
from perception.ingest_head import Config, HeadIngest
from perception.people import REGREET_AFTER_SECONDS
from perception.replay import (
    RecordingWakeSink,
    ReplayClock,
    ReplayFetcher,
    RunObserver,
    Sequence,
    _iso,
    _parse_iso,
)
from perception.tick import (
    AppRestarter,
    LogLedger,
    NeverIdle,
    PerceptionTick,
    build_stages,
)

log = logging.getLogger("arrival_replay")

SEQUENCE = "~/bench-archive/31/34-c3-enter-dwell-leave"
MANIFEST_SHA256 = "99b24e0cfc6db28285bfb5f182b66bf7c4d390d79a868130e9482dbb6c7f6c8c"
LABEL = "Ryan"
#: The absence between the two passes. Over `IDENTITY_LINGER_S` 600 and over
#: `PERSON_ENTER_REFRACTORY_S` 600 -- a shorter gap would be a
#: `person.reappear` (rules 5) and would never reach the arrival check at all.
ABSENCE_S = 900.0
TICK_S = 0.125            # 8 Hz, the recording's pull rate


# ======================================================================
# the seeded gallery
# ======================================================================


class SeededGallerySink:
    """The replay's log sink, plus the one read leg a replay does not have.

    `build_stages` reads `getattr(sink, "query", None)` and hands it to
    `FaceStage`, which is the only way a gallery is ever loaded. Everything
    else -- `append`, `set`, `close` -- forwards to the real log sink, so no
    row this run produces can reach the store.

    The rows are the shape `gallery.load_gallery` actually reads, including the
    task 34 Part C join: the named row carries `face_person_id`, the bank lives
    under `anon:<pid>`, and the two are joined here rather than in the store
    ("Store.query: never joins -- a join is a view").
    """

    def __init__(self, inner: Any, *, label: str, pid: str, vectors: list[Any]) -> None:
        self.inner = inner
        self.label, self.pid, self.vectors = label, pid, list(vectors)
        self.queries: list[dict[str, Any]] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def query(self, table: str, where: Any = None, order: Any = None,
              limit: Any = None) -> list[dict[str, Any]]:
        self.queries.append({"table": table, "where": where, "limit": limit})
        if table == "entities":
            return [{
                "key": f"id:{self.label}", "id": f"id:{self.label}",
                "kind": "person", "label": self.label,
                "face_person_id": self.pid,
                "writer": "bench.35.partA.fixture",
            }]
        if table == "face_prototypes":
            return [{"person_key": f"anon:{self.pid}", "prototype_index": i,
                     "quality": None,
                     "embedding": np.asarray(v, dtype="<f4").tobytes()}
                    for i, v in enumerate(self.vectors)]
        return []


# ======================================================================
# the second pass: the same frames, both clocks moved on
# ======================================================================


class OffsetFetcher(ReplayFetcher):
    """`ReplayFetcher` with both clocks shifted by `offset_s`.

    `ReplayFetcher` rebases the recording to t=0; this rebases it to
    t=`offset_s` and moves the wall stamps with it, so the second pass is a
    later visit rather than the clock going backwards under `CameraHealth`,
    the tracker and `state.room_now.ts`.
    """

    def __init__(self, sequence: Sequence, clock: ReplayClock, offset_s: float) -> None:
        super().__init__(sequence, clock)
        self._off = float(offset_s)
        self._t0 -= self._off

    def fetch(self):  # noqa: ANN201 -- the base class's FetchResult
        res = super().fetch()
        if not res.recv_ts:
            return res
        wall = _parse_iso(res.recv_ts) + self._off
        self.clock.advance(res.recv_monotonic, wall)
        return dataclasses.replace(res, recv_ts=_iso(wall))


# ======================================================================
# the run
# ======================================================================


def run_pass(*, seq: Sequence, config: Config, stages: list[Any], room: Any,
             sink: Any, clock: ReplayClock, offset_s: float,
             name: str) -> RunObserver:
    """One replay of the sequence through the already-built deployed stages."""
    fetcher = (OffsetFetcher(seq, clock, offset_s) if offset_s
               else ReplayFetcher(seq, clock))
    ingest = HeadIngest(config, fetcher=fetcher, clock=clock.mono)
    observer = RunObserver(room.persons, room, clock)
    tick = PerceptionTick(
        config,
        ingest=ingest,
        stages=[*stages, observer],
        ledger=sink,
        restarter=AppRestarter(config, NeverIdle(), clock=clock.mono),
        clock=clock.mono,
        sleep=lambda _s: None,
        stages_info={"replay": str(seq.dir), "pass": name,
                     "clock": "the recording's receive times"},
    )
    t0 = time.perf_counter()
    tick.run(stop=lambda: fetcher.exhausted, max_ticks=len(seq.rows))
    log.info("pass %s: %s ticks, %.1f s recorded, %.1f s wall",
             name, len(seq.rows), seq.span_s, time.perf_counter() - t0)
    return observer


def empty_room(persons: Any, clock: ReplayClock, *, seconds: float) -> float:
    """The absence: the room model's own empty tick, at the recording's rate.

    This is what `PersonsStage.update_stage` does on a tick with no faces
    (caveat 8: an empty tick ages tracks, clears the ledger's live tokens and
    decays the room), driven directly rather than through `FaceStage`, whose
    `last` still holds the recording's final -- and fresh -- result.
    """
    t = clock.mono()
    wall = clock.wall()
    end = t + seconds
    while t < end:
        t += TICK_S
        wall += TICK_S
        clock.advance(t, wall)
        result = persons.tracker.assign([], t)
        persons.tracker.update(t, result)
        persons.ledger.assign_tick([], t)
        persons.people.tick(persons.tracker.live(), t)
    return t


def arrivals(wakes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [w for w in wakes if str(w.get("kind", "")).startswith("arrival:")]


def events(observer: RunObserver) -> list[dict[str, Any]]:
    return [e for e in observer.events]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sequence", default=SEQUENCE)
    ap.add_argument("--label", default=LABEL)
    ap.add_argument("--absence-s", type=float, default=ABSENCE_S)
    ap.add_argument("--report", default="bench/35/gx10-1/35a-arrival-seeded-replay.json")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, stream=sys.stdout,
                        format="%(levelname)s %(name)s: %(message)s")
    log.setLevel(logging.INFO)

    seq = Sequence.load(args.sequence)
    bad = seq.verify()
    rehash = (f"{seq.meta.get('frames_fresh')} frames re-hashed against the "
              f"manifest, {'ALL MATCH' if not bad else f'{len(bad)} MISMATCH'}")
    print(f"sequence:  {seq.dir}")
    print(f"manifest:  {seq.meta.get('manifest_sha256')}")
    print(f"re-hash:   {rehash}")
    if bad:
        print(f"           {bad[:5]}")
        return 2

    report: dict[str, Any] = {
        "task": "35 A.2", "box": "gx10-1", "sequence": str(seq.dir),
        "manifest_sha256": seq.meta.get("manifest_sha256"),
        "manifest_sha256_expected": MANIFEST_SHA256,
        "frames_rehashed": seq.meta.get("frames_fresh"),
        "rehash": rehash,
        "label": args.label, "absence_s": args.absence_s,
        "regreet_after_s": REGREET_AFTER_SECONDS,
        "store_sink": "log (forced off, as --replay does)",
    }
    failures: list[str] = []

    # ---- pass 0: the deployed empty gallery, to harvest one bank --------
    clock0 = ReplayClock()
    sink0 = LogLedger("bench 35 A.2 fixture: the store sink is OFF")
    stages0, info0, close0, _ = build_stages(
        sink0, clock=clock0.mono, wall=clock0.wall,
        wakes=RecordingWakeSink(),
        faces_path=str(seq.dir / "faces-replay.json"),
        frame_path=str(seq.dir / "frame-replay.jpg"), persist=False)
    room0 = next(s for s in stages0 if getattr(s, "name", "") == "room")
    try:
        run_pass(seq=seq, config=Config.from_env(), stages=stages0, room=room0,
                 sink=sink0, clock=clock0, offset_s=0.0, name="0-harvest")
        ledger = room0.persons.ledger
        banks = sorted(ledger.persons.values(), key=lambda p: -len(p.prototypes))
        report["harvest"] = {
            "gallery": info0["faces"].get("gallery"),
            "pids": {p.pid: len(p.prototypes) for p in banks},
        }
        if not banks or not banks[0].prototypes:
            print("no bank was minted on the harvest pass; nothing to seed")
            return 2
        bank = banks[0]
        vectors = [np.asarray(p.vector, dtype=np.float32) for p in bank.prototypes]
        report["seeded_bank"] = {"pid": bank.pid, "prototypes": len(vectors),
                                 "dim": int(vectors[0].size)}
        print(f"harvest:   pid {bank.pid}, {len(vectors)} prototypes "
              f"({', '.join(f'{p.pid}:{len(p.prototypes)}' for p in banks)})")
    finally:
        close0()

    # ---- the seeded gallery, and the two passes -------------------------
    clock = ReplayClock()
    inner = LogLedger("bench 35 A.2 fixture: the store sink is OFF")
    sink = SeededGallerySink(inner, label=args.label, pid=bank.pid, vectors=vectors)
    wake_sink = RecordingWakeSink()
    stages, info, close, _ = build_stages(
        sink, clock=clock.mono, wall=clock.wall, wakes=wake_sink,
        faces_path=str(seq.dir / "faces-replay.json"),
        frame_path=str(seq.dir / "frame-replay.jpg"), persist=False)
    room = next(s for s in stages if getattr(s, "name", "") == "room")
    persons = room.persons
    gallery = info["faces"].get("gallery") or {}
    report["gallery"] = gallery
    print(f"gallery:   {gallery}")
    if not gallery.get("people"):
        failures.append("the seeded gallery is empty; the fixture seeded nothing")

    try:
        # rules 7's clause is about the absence BEFORE the sighting, so the
        # fixture states what the robot knew before the recording starts: it
        # saw him a moment ago. Exactly the live state at 07:17Z.
        persons.people.identity_last_seen[args.label] = clock.mono()
        report["seeded_identity_last_seen"] = clock.mono()

        obs1 = run_pass(seq=seq, config=Config.from_env(), stages=stages,
                        room=room, sink=sink, clock=clock, offset_s=0.0,
                        name="1-first-sighting")
        wakes1 = list(wake_sink.wakes)
        names1 = sorted({n for r in obs1.rows for n in r["names"]})
        enters1 = [e for e in events(obs1)
                   if e["type"] in ("person.enter", "person.reappear")]
        report["pass1"] = {
            "ticks": len(obs1.rows), "names": names1,
            "events": [f"{e['type']} {e['key']}" for e in events(obs1)],
            "wakes": [w["kind"] for w in wakes1],
            "arrivals": arrivals(wakes1),
        }
        print(f"pass 1:    names {names1}, wakes {[w['kind'] for w in wakes1]}")
        if args.label not in names1:
            failures.append(
                f"pass 1: the seeded gallery never named anybody (names={names1}); "
                "the suppression below would prove nothing")
        if not any(e["key"] == f"id:{args.label}" for e in enters1):
            failures.append(f"pass 1: no enter for id:{args.label}")
        if arrivals(wakes1):
            failures.append(
                f"pass 1: {len(arrivals(wakes1))} arrival wake(s) at the first "
                f"sighting, inside {REGREET_AFTER_SECONDS} s of the seeded "
                f"last-seen: {arrivals(wakes1)}")

        # ---- the absence -------------------------------------------------
        before = clock.mono()
        empty_room(persons, clock, seconds=args.absence_s)
        idle_wakes = list(persons.people.wakes)
        persons.people.wakes = []
        left = [e.as_dict() for e in persons.people.events
                if e.type == "person.leave" and e.key == f"id:{args.label}"]
        report["absence"] = {
            "from_s": round(before, 3), "to_s": round(clock.mono(), 3),
            "seconds": round(clock.mono() - before, 3),
            "left": left, "wakes": [w["kind"] for w in idle_wakes],
            "entities_left": sorted(persons.people.entities),
        }
        print(f"absence:   {clock.mono() - before:.0f} s empty, "
              f"person.leave for id:{args.label}: {bool(left)}")
        if not left:
            failures.append(
                f"the absence never emitted person.leave for id:{args.label}; "
                "the re-entry below would not be one")
        if idle_wakes:
            failures.append(f"an empty room minted wakes: {idle_wakes}")

        # ---- pass 2: the re-entry ----------------------------------------
        obs2 = run_pass(seq=seq, config=Config.from_env(), stages=stages,
                        room=room, sink=sink, clock=clock,
                        offset_s=clock.mono(), name="2-re-entry")
        wakes2 = wake_sink.wakes[len(wakes1):]
        arr2 = arrivals(wakes2)
        report["pass2"] = {
            "ticks": len(obs2.rows),
            "events": [f"{e['type']} {e['key']}" for e in events(obs2)],
            "wakes": [w["kind"] for w in wakes2],
            "arrivals": arr2,
        }
        print(f"pass 2:    wakes {[w['kind'] for w in wakes2]}")
        for w in arr2:
            print(f"           {w['kind']}  at {w['at']:.3f}  "
                  f"away_s {w['away_s']}  key {w['key']}")
        if len(arr2) != 1:
            failures.append(
                f"pass 2: expected exactly one arrival:{args.label} at the "
                f"re-entry, got {[w['kind'] for w in arr2]}")
        else:
            w = arr2[0]
            if w["kind"] != f"arrival:{args.label}":
                failures.append(f"pass 2: wrong wake {w['kind']}")
            if w["away_s"] is None or w["away_s"] < REGREET_AFTER_SECONDS:
                failures.append(
                    f"pass 2: away_s {w['away_s']} is under "
                    f"{REGREET_AFTER_SECONDS} s")
    finally:
        close()

    report["failures"] = failures
    report["result"] = "PASS" if not failures else "FAIL"
    out = pathlib.Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print()
    for f in failures:
        print(f"[FAIL] {f}")
    print(f"{report['result']}: one arrival wake at the re-entry, none at the "
          f"first sighting")
    print(f"report: {out}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
