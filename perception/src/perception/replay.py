"""Record a live frame sequence, and replay it through the tick on the file
clock. Task 31 Part C.3.

WHAT THE BRIEF ASKS FOR (`docs/tasks/31-head-perception-slice-1.md`, C.3):
"record three sequences from the live pull (empty room; one person arriving,
dwelling, leaving; two people) as JPEG files with their receive times under
`~/bench-archive/31/` (over 5 MB; sha256 and path in the results), replay them
through the tick with the clock from the file times, and assert the rules:
admit after the ramp, the dwell wake once, forget after absence, `n_present`
right at every step."

BOTH HALVES GO THROUGH THE DEPLOYED ENTRY POINT, AND THAT IS THE POINT.
`perception-tick --record <name>` and `perception-tick --replay <dir>` are
flags on `perception.tick.main()` -- the same console the unit's ExecStart
names. Part E's third gate (results 31, "the deployed entry point had been
building the tick with no stages"): a bench script that assembles the pipeline
by hand hid a tick that ran no detector for five parts. A recorder that was a
bench script would hide the next one. So the recorder wraps `HeadIngest` and
the replayer replaces only its `HeadFetcher`; every stage, the ring, the fault
line, the summary row and `build_stages` are untouched and are the deployed
ones.

THE CLOCK COMES FROM THE FILES. `ReplayClock` is handed to
`PerceptionTick(clock=)`, to `HeadIngest(clock=)` (so `CameraHealth` ages on
it), to `PersonsStage(clock=)` (so the tracker, the anonymous ledger and the
room model age on it) and to `RoomStage(wall=)` (so `state.room_now.ts` is the
recording's wall time). It advances exactly once per tick, inside
`ReplayFetcher.fetch()`, to the `recv_monotonic` the recorder wrote for that
frame -- rebased so the first frame is t=0. Nothing in the replay reads
`time.monotonic()` or `time.time()` for a decision, and `sleep` is a no-op, so
a 90 s capture replays in about the time its decodes and inferences take and
gives the same answer every time.

WHAT IS NOT RECORDED, AND WHY THAT IS FINE. The recorder writes one manifest
row per TICK, not per frame: a 304 (the same frame again), a 503 (the dark
camera) and a transport error are rows with no file. That is what makes the
replay reproduce caveat 8's two signatures -- a 304 streak and a 503 streak --
instead of a tidied-up stream of fresh frames. `fetch_ms` on a replayed row is
the LIVE fetch time from the recording, not the cost of reading the file: the
ring's `fetch` column then reports what the link cost when the sequence was
taken, which is the honest number, and the replay's own disk read is counted
in `total` like everything else.

THE STORE SINK IS OFF FOR BOTH, IN CODE. results 31, "Part C: why the tick's
store sink is OFF for every cell": a tick writing `unknowns: 1` into the live
brain while a person stands in frame re-creates the 02:38Z loop, in which the
render told the model on every voice turn that an unidentified person was
present and it asked Ryan his name again and again. A recording of a person is
exactly that cell. `--record` and `--replay` therefore force the log sink
whatever `PERCEPTION_STORE_SOCKET` says, and say so on the first line.

THESE RECORDINGS CONTAIN A FACE. They live under `~/bench-archive/31/`, never
under `bench/` (CLAUDE.md: no file over 5 MB under `bench/`, and a sequence is
tens of megabytes), are never committed and never leave the box. What goes in
the results is the path and the sha256.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import os
import pathlib
import time
from dataclasses import dataclass, field
from typing import Any

from .ingest_head import (
    DARK,
    ERROR,
    FRESH,
    UNCHANGED,
    Config,
    FetchResult,
    describe,
    parse_etag,
)
from .people import PERSON_LEAVE_HOLD_S
from .persistence import IN_VIEW_GRACE_S, PERSON_FORGET_TH, PERSON_TTL_S
from .persons import ANON_WAKE_DWELL_S, MINT_FRAMES, MINT_WINDOW_S
from .row_keys import (
    PERSON_ENTER,
    PERSON_LEAVE,
    PERSON_REAPPEAR,
    ROOM_N_PRESENT,
    ROOM_ROSTER,
    ROOM_UNKNOWNS,
    ROSTER_ENTERED,
    ROSTER_IN_VIEW,
    ROSTER_LAST_SEEN_AGE_S,
    ROSTER_PERSISTENCE,
    ROSTER_PRESENT_S,
    TICK_HEAD_ATTEMPTS,
    TICK_HEAD_BACKOFF_S,
    TICK_HEAD_FAIL_CLASS,
    TICK_HEAD_FAILURES,
    TICK_HEAD_OUTAGE_S,
    TICK_HEAD_OUTAGE_SINCE,
    TICK_HEAD_SKIPPED,
)

log = logging.getLogger(__name__)

#: Where sequences live. CLAUDE.md's large-artefact rule names
#: `~/bench-archive/<task>/`; the brief names `~/bench-archive/31/`.
SEQUENCE_ROOT = "~/bench-archive/31"

MANIFEST_NAME = "manifest.jsonl"
META_NAME = "meta.json"
FRAMES_DIR = "frames"
EXPECT_NAME = "expect.json"

#: The manifest's format version, so a later slice replaying a golden sequence
#: knows what it is reading. These sequences outlive this task by design
#: ("they stay for every later slice").
MANIFEST_VERSION = 1


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _parse_iso(ts: str) -> float:
    return _dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


# ======================================================================
# the recorder
# ======================================================================


@dataclass
class RecorderCounters:
    ticks: int = 0
    fresh: int = 0
    unchanged: int = 0
    dark: int = 0
    errors: int = 0
    bytes: int = 0


class SequenceRecorder:
    """One directory per sequence: the JPEGs, one manifest row per tick, meta.

        ~/bench-archive/31/<name>/
            meta.json           what the run was, closed out at the end
            manifest.jsonl      one row per TICK, in order
            frames/<i>-j<seq>.jpg

    THE ETAG AND THE RECEIVE TIME SURVIVE PER FRAME, which the brief requires
    for two separate reasons: the replay's clock is the receive times, and C.5
    wants the encoder's sequence numbers (`"<salt>-j<seq>"`, rules 10) so
    perception's frame can be put beside the camera tool's. Both are on every
    manifest row and the sequence is in the file name as well, so a frame that
    is separated from its manifest still names itself.
    """

    def __init__(self, directory: str | os.PathLike[str], *, name: str = "",
                 config: Config | None = None, note: str = "") -> None:
        self.dir = pathlib.Path(directory).expanduser()
        self.frames_dir = self.dir / FRAMES_DIR
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.name = name or self.dir.name
        self.note = note
        self.config = config
        self.counters = RecorderCounters()
        self._manifest = (self.dir / MANIFEST_NAME).open("w", encoding="utf-8")
        self._t0: float | None = None
        self._first_ts: str | None = None
        self._last_ts: str | None = None
        self.started_ts = _iso(time.time())
        self._describe: dict[str, Any] = {}

    # ---- one tick ------------------------------------------------------

    def observe(self, result: FetchResult) -> dict[str, Any]:
        """Write this tick's row, and its JPEG if the frame was new."""
        c = self.counters
        i = c.ticks
        c.ticks += 1
        if self._t0 is None:
            self._t0 = result.recv_monotonic
        row: dict[str, Any] = {
            "i": i,
            "t": round(result.recv_monotonic - self._t0, 6),
            "kind": result.kind,
            "status": result.status,
            "etag": result.etag,
            "seq": result.seq,
            "salt": result.salt,
            "recv_ts": result.recv_ts,
            "fetch_ms": round(result.fetch_ms, 3),
        }
        if result.recv_ts:
            self._first_ts = self._first_ts or result.recv_ts
            self._last_ts = result.recv_ts
        if result.error:
            row["error"] = result.error
        if result.kind == FRESH and result.payload is not None:
            name = f"{i:06d}-j{result.seq if result.seq is not None else 'x'}.jpg"
            (self.frames_dir / name).write_bytes(result.payload)
            row["file"] = f"{FRAMES_DIR}/{name}"
            row["bytes"] = len(result.payload)
            row["sha256"] = hashlib.sha256(result.payload).hexdigest()
            c.fresh += 1
            c.bytes += len(result.payload)
        elif result.kind == UNCHANGED:
            c.unchanged += 1
        elif result.kind == DARK:
            c.dark += 1
        elif result.kind == ERROR:
            c.errors += 1
        self._manifest.write(json.dumps(row) + "\n")
        return row

    def describe_ingest(self, described: dict[str, Any]) -> None:
        """What `ingest_head.describe()` said about the live run, kept on meta."""
        self._describe = dict(described)

    # ---- the end -------------------------------------------------------

    def close(self) -> dict[str, Any]:
        if self._manifest.closed:
            return self.meta()
        self._manifest.flush()
        self._manifest.close()
        meta = self.meta()
        (self.dir / META_NAME).write_text(json.dumps(meta, indent=2, default=str) + "\n",
                                          encoding="utf-8")
        log.info("perception.replay: recorded %s ticks (%s fresh, %.1f MB) to %s",
                 self.counters.ticks, self.counters.fresh,
                 self.counters.bytes / 1e6, self.dir)
        return meta

    def meta(self) -> dict[str, Any]:
        manifest = self.dir / MANIFEST_NAME
        span = None
        if self._first_ts and self._last_ts:
            span = round(_parse_iso(self._last_ts) - _parse_iso(self._first_ts), 3)
        cfg = self.config
        return {
            "version": MANIFEST_VERSION,
            "name": self.name,
            "note": self.note,
            "task": "31 C.3",
            "box": os.uname().nodename,
            "started": self.started_ts,
            "finished": _iso(time.time()),
            "first_recv_ts": self._first_ts,
            "last_recv_ts": self._last_ts,
            "span_s": span,
            "ticks": self.counters.ticks,
            "frames_fresh": self.counters.fresh,
            "frames_unchanged": self.counters.unchanged,
            "frames_dark": self.counters.dark,
            "frames_error": self.counters.errors,
            "bytes": self.counters.bytes,
            "camera_url": cfg.camera_url if cfg else None,
            "pull_hz": cfg.pull_hz if cfg else None,
            "ingest": self._describe,
            "manifest_sha256": (hashlib.sha256(manifest.read_bytes()).hexdigest()
                                if manifest.exists() else None),
            "privacy": ("These frames contain a face. They stay on this box under "
                        "~/bench-archive/31/, never under bench/, never committed, "
                        "never sent anywhere (task 31 C.3)."),
        }


class RecordingIngest:
    """`HeadIngest` with a recorder bolted to `poll()`. Everything else passes
    through, so `tick.py` cannot tell the difference and the recording is taken
    on the deployed path rather than beside it."""

    def __init__(self, inner: Any, recorder: SequenceRecorder) -> None:
        self._inner = inner
        self._recorder = recorder

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def poll(self) -> tuple[Any, FetchResult]:
        slot, result = self._inner.poll()
        self._recorder.observe(result)
        return slot, result

    def close(self) -> None:
        # What the live run turned out to be -- the connection mode the Pi
        # allowed, the decoder that built, every decoder that did not -- is
        # only knowable after the first response, so it is taken here and put
        # on the sequence's meta. A replay of this sequence then says what it
        # is a replay OF.
        try:
            self._recorder.describe_ingest(describe(self._inner))
        except Exception:  # noqa: BLE001 -- a missing description is not a lost recording
            log.warning("perception.replay: could not describe the ingest", exc_info=True)
        self._inner.close()
        self._recorder.close()


# ======================================================================
# the replay: the clock, the fetcher, the sequence
# ======================================================================


class ReplayClock:
    """The one clock of a replay, driven by the recorded receive times.

    `mono()` is the monotonic clock every ageing rule in the stack reads
    (`CameraHealth`, `TrackManager`, `AnonLedger`, `PeopleModel`, the tick's own
    cadence and summary window). `wall()` is the wall clock `state.room_now.ts`
    and the `entities` rows are stamped with. Both are the RECORDING's, so two
    replays of one sequence produce the same timestamps to the millisecond.

    It advances only in `ReplayFetcher.fetch()`, which is the first thing a
    tick does -- so every stage in a tick sees one consistent reading, the same
    invariant `PersonsStage.assign_stage` records for the live path.
    """

    def __init__(self) -> None:
        self._mono = 0.0
        self._wall = 0.0
        self.set = False

    def advance(self, t: float, wall: float) -> None:
        self._mono = t
        self._wall = wall
        self.set = True

    def mono(self) -> float:
        return self._mono

    def wall(self) -> float:
        return self._wall


@dataclass
class Sequence:
    """A recorded sequence, read off disk."""

    dir: pathlib.Path
    meta: dict[str, Any]
    rows: list[dict[str, Any]]

    @classmethod
    def load(cls, directory: str | os.PathLike[str]) -> Sequence:
        d = pathlib.Path(directory).expanduser()
        if not d.is_dir():
            raise FileNotFoundError(f"no such sequence directory: {d}")
        manifest = d / MANIFEST_NAME
        if not manifest.exists():
            raise FileNotFoundError(f"{d} has no {MANIFEST_NAME}; is it a sequence?")
        rows = [json.loads(line) for line in
                manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not rows:
            raise ValueError(f"{manifest} is empty")
        meta_path = d / META_NAME
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        return cls(dir=d, meta=meta, rows=rows)

    @property
    def span_s(self) -> float:
        return float(self.rows[-1]["t"]) - float(self.rows[0]["t"])

    def expectation(self) -> dict[str, Any] | None:
        p = self.dir / EXPECT_NAME
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def verify(self) -> list[str]:
        """Re-hash every frame against the manifest. Returns the mismatches."""
        bad: list[str] = []
        for row in self.rows:
            f = row.get("file")
            if not f:
                continue
            path = self.dir / f
            if not path.exists():
                bad.append(f"{f}: missing")
                continue
            if row.get("sha256") and hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                bad.append(f"{f}: sha256 mismatch")
        return bad


class ReplayFetcher:
    """A `HeadFetcher` that reads the manifest instead of the link.

    The ONLY piece of the live path this replaces. `HeadIngest` still does the
    decode, still builds the `Frame` and the `FrameSlot`, still drives
    `CameraHealth`; `tick.py` still calls every stage on every tick. So a
    replayed 304 streak ages the tracker exactly as the live one did, which is
    the whole reason the manifest has a row per tick and not per frame.
    """

    def __init__(self, sequence: Sequence, clock: ReplayClock) -> None:
        self.sequence = sequence
        self.clock = clock
        self._rows = iter(sequence.rows)
        self._t0 = float(sequence.rows[0]["t"])
        first_ts = next((r["recv_ts"] for r in sequence.rows if r.get("recv_ts")), None)
        self._wall0 = _parse_iso(first_ts) if first_ts else time.time()
        self.exhausted = False
        self.served = 0
        self._last_etag: str | None = None
        #: TASK 229: the window counters `HeadIngest.head_fetch_snapshot()`
        #: asks every fetcher for. Reset by `reset_window_counts()`.
        self._w_attempts = 0
        self._w_failures = 0

    @property
    def connection_mode(self) -> str:
        return "replay"

    @property
    def connection_evidence(self) -> dict[str, Any]:
        return {"replay": str(self.sequence.dir),
                "recorded_connection": (self.sequence.meta.get("ingest") or {})
                .get("connection_mode")}

    @property
    def last_etag(self) -> str | None:
        return self._last_etag

    # ---- task 229: the head-fetch counter's half of the fetcher contract ---
    #
    # `HeadIngest.head_fetch_snapshot()` asks its fetcher for these, and
    # `tick.py:summary_row` puts the answer on every `tick_summary`. Without
    # them a replay raises `AttributeError` inside `summary_row()` on its first
    # summary -- every replay red, the gate included. Found before the replay
    # arm ran, by reading which fetcher `--replay` installs.
    #
    # THE VALUES ARE TRUE AND NOT PLACEHOLDERS, which is why they are
    # implemented here rather than guarded away in `HeadIngest`: this fetcher
    # really does attempt on every tick (it reads the manifest), really never
    # declines one, and really has no backoff, so `attempts == served`,
    # `skipped == 0` and the four gauges are the no-outage reading. A replay's
    # `head_fetch` block therefore says what a replay did, and a reader who
    # finds `skipped` 0 and `backoff_s` 0.0 on a replay row is reading a fact
    # rather than a hole.

    def window_counts(self) -> dict[str, Any]:
        """Attempts this window. A PURE READ, matching `HeadFetcher`'s.

        IT WAS A TAKE, AND THIS PATH IS WHERE THAT SHOWED. `summary_row()` has
        two callers and `run()`'s `finally` reaches the first before
        `tick.py`'s `_replay` builds the report, so a take here published
        `attempts: 0, skipped: 0` into every replay report over a run that
        attempted on all 370 or 682 ticks. The reset is
        `reset_window_counts()`, called from `write_summary()`.
        """
        return {TICK_HEAD_ATTEMPTS: self._w_attempts,
                TICK_HEAD_SKIPPED: 0,
                TICK_HEAD_FAILURES: self._w_failures}

    def reset_window_counts(self) -> None:
        self._w_attempts = self._w_failures = 0

    def backoff_snapshot(self) -> dict[str, Any]:
        """No backoff exists on this path, so the gauges read as no outage."""
        return {TICK_HEAD_BACKOFF_S: 0.0, TICK_HEAD_FAIL_CLASS: None,
                TICK_HEAD_OUTAGE_SINCE: None, TICK_HEAD_OUTAGE_S: None}

    def take_recovery(self) -> dict[str, Any] | None:
        """A replay has no outage to recover from."""
        return None

    @property
    def backoff_s(self) -> float:
        return 0.0

    def fetch(self) -> FetchResult:
        self._w_attempts += 1
        try:
            row = next(self._rows)
        except StopIteration:
            self.exhausted = True
            self._w_failures += 1
            # One empty tick rather than an exception: the loop's stop check
            # runs before the next tick, and a half-finished tick would put a
            # tick's worth of ageing into the timeline that the recording
            # never had.
            return FetchResult(kind=ERROR, error="sequence exhausted",
                               recv_monotonic=self.clock.mono(),
                               recv_ts=_iso(self.clock.wall()))
        t = float(row["t"]) - self._t0
        wall = (_parse_iso(row["recv_ts"]) if row.get("recv_ts") else self._wall0 + t)
        self.clock.advance(t, wall)
        self.served += 1
        salt, seq = parse_etag(row.get("etag"))
        payload = None
        if row.get("file"):
            payload = (self.sequence.dir / row["file"]).read_bytes()
        if row.get("etag"):
            self._last_etag = row["etag"]
        return FetchResult(
            kind=row["kind"],
            status=row.get("status"),
            etag=row.get("etag"),
            seq=row.get("seq", seq),
            salt=row.get("salt", salt),
            payload=payload,
            fetch_ms=float(row.get("fetch_ms") or 0.0),
            recv_ts=row.get("recv_ts") or _iso(wall),
            recv_monotonic=t,
            error=row.get("error"),
            http_version="replay",
            connection_reused=False,
        )

    def close(self) -> None:
        return None


# ======================================================================
# what the replay watches
# ======================================================================


class RunObserver:
    """A stage, appended last, that records what the room said on every tick.

    It reads `RoomStage.last_payload` -- which is set on EVERY tick, including
    the ones whose write is skipped because nothing changed -- so "n_present
    right at every step" is checked against every step, not against the subset
    of steps that happened to be written. It decides nothing and is the only
    thing in the replay that is not in the deployed tick; it shows in the ring
    under its own name, `observe`.
    """

    name = "observe"

    def __init__(self, persons: Any, room: Any, clock: ReplayClock) -> None:
        self.persons = persons
        self.room = room
        self.clock = clock
        self.rows: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []

    def __call__(self, slot: Any) -> None:
        payload = self.room.last_payload or {}
        t = self.clock.mono()
        for event in self.persons.last_events:
            self.events.append({"t": round(event.at, 3), "ts": _iso(self.clock.wall()),
                                **event.as_dict()})
        roster = payload.get(ROOM_ROSTER) or []
        # Task 32 Part A.2: the sharpness of every tile embedded on this tick.
        # `quality` is written to `face_prototypes.quality` and gates nothing,
        # and this is where its distribution on real frames comes from -- a
        # replay report is the only place this box produces one without a
        # camera. `pytest` cannot: the workspace venv has no cv2, so it never
        # builds a tile at all.
        last = getattr(self.persons.faces, "last", None)
        quality = [round(f.quality, 2) for f in (getattr(last, "faces", None) or [])
                   if getattr(f, "quality", None) is not None]
        self.rows.append({
            "i": len(self.rows),
            "t": round(t, 3),
            "ts": payload.get("ts"),
            "fresh": bool(slot.fresh),
            "camera": slot.camera,
            "camera_ok": bool(slot.camera_ok),
            "n_present": payload.get(ROOM_N_PRESENT),
            "people": payload.get("people"),
            "unknowns": payload.get(ROOM_UNKNOWNS),
            "names": list(payload.get("names") or []),
            "faces": len(getattr(last, "faces", None) or []),
            "quality": quality,
            # Task 35 Part B: the ledger's minted pids, so R2 can assert that
            # an entity reached the roster on the mint evidence and not on a
            # timer of its own.
            "minted": sorted(self.persons.ledger.persons),
            "banked": sorted(pid for pid, p in self.persons.ledger.persons.items()
                             if p.prototypes),
            "roster": [{"key": r.get("key"), "identity": r.get("identity"),
                        "pid": r.get("pid"), "status": r.get("status"),
                        "persistence": r.get(ROSTER_PERSISTENCE),
                        "entered": r.get(ROSTER_ENTERED),
                        "in_view": r.get(ROSTER_IN_VIEW),
                        "last_seen_age_s": r.get(ROSTER_LAST_SEEN_AGE_S),
                        # TASK 35 PART B: `present_duration_s` WAS READ HERE
                        # AND `room.RoomStage._person` HAS NEVER PUBLISHED IT
                        # -- the key is `present_s`. Every row carried None,
                        # so R2's `first_seen_t` map was empty, so its
                        # `delays` list was empty, so `early` was empty, and
                        # R2 PASSED WITHOUT ASSERTING ANYTHING on both
                        # recorded sequences ("delay from first sighting []
                        # s, all >= 3.0 s" in its own pass line, results 34
                        # and `bench/35/gx10-1/35a-replay-baseline.json`).
                        # Same class of fault as task 34's `pcm_bytes`:
                        # asking for a key that does not exist returns
                        # nothing, which is not the same as a field being
                        # empty.
                        "present_s": r.get(ROSTER_PRESENT_S)}
                       for r in roster],
        })
        # TASK 36 PART J: THIS ROW MIRRORS `room_now`'s SPELLING ON PURPOSE and
        # is read back below by `assert_rules`, so both sides use
        # `row_keys`' constants and the projection cannot drift from the
        # source it is a projection of. The output keys stay literal: this dict
        # is a writer here, and what pins a writer is the round-trip test
        # (`tests/rules/test_row_keys.py`), not the lint.


class RecordingWakeSink:
    """Wraps the real wake sink so the replay can assert on what was MINTED.

    Nothing is delivered by either layer: the brain has no wake transport for a
    second process (results 31 B.3.9), presence wakes are disarmed brain-side
    for this task, and the store sink is off anyway. `delivered` is recorded
    from the inner sink's own return value rather than assumed.
    """

    def __init__(self, inner: Any = None) -> None:
        self.inner = inner
        self.wakes: list[dict[str, Any]] = []

    def deliver(self, wake: dict[str, Any]) -> bool:
        delivered = bool(self.inner.deliver(wake)) if self.inner is not None else False
        self.wakes.append({**wake, "delivered": delivered})
        return delivered


# ======================================================================
# the assertions
# ======================================================================


@dataclass
class Check:
    """One assertion, its rules-file row, and what it saw."""

    name: str
    rule: str
    status: str               # pass | fail | not-exercised | cannot-assert
    detail: str = ""
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status != "fail"

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "rule": self.rule, "status": self.status,
                "detail": self.detail, **({"data": self.data} if self.data else {})}


#: The rules that CANNOT be asserted on any sequence this slice can record, with
#: the thing that is missing. The brief: "if an assertion cannot be made because
#: the condition needs something we do not have (a second viewpoint, a gallery),
#: say so rather than weakening it."
CANNOT_ASSERT = (
    ("arrival:<name> fires on a known person",
     "rules 7, `arrival:<name>` (presence.py:101, 2073-2084)",
     "NEEDS A GALLERY. results 31 B.1.7: there is no enrolment set -- `entities` "
     "holds no person with an embedding -- so `gallery.NO_ENROLMENT` stands, no "
     "track ever reaches `known`, no entity ever carries a name, and the wake "
     "cannot be minted at all. Asserting the unknown-dwell wake in its place "
     "would be asserting a different rule."),
    ("identity entry, hysteresis and the 300 s re-greet",
     "rules 2, strict entry / hysteresis hold; rules 7's 300 s clause",
     "NEEDS A GALLERY, same row as above: every vote in the window is `None`, so "
     "`status` never leaves `identifying`/`unknown_stable` and neither the entry "
     "bar (share >= 0.70, mean cos >= 0.40) nor the hold (0.50 / 0.30) is ever "
     "reached on a recorded sequence."),
    ("person.leave across two viewpoints",
     "rules 1, `Forget threshold, objects` / `What counts as a new viewpoint`",
     "NEEDS A SECOND VIEWPOINT -- AND ON A RECORDED SEQUENCE THAT IS A FACT "
     "ABOUT THE REPLAY, NOT ABOUT THE PROTOCOL. The warrant this entry used to "
     "give EXPIRED: it read 'body protocol v1 carries no head-pose frame and "
     "nothing retains the previous frame for an LK estimate' (results 31 "
     "B.2.1), and contract 3.5 then froze `pose` while task 38 E.2 gave "
     "`Viewpoints.bump()` its caller in `body_pose.HeadPoseMotion._maybe_bump`. "
     "The CONCLUSION survives on the replay's own scoping instead, which is "
     "narrower and is what this list is about: `--replay` forces "
     "`PERCEPTION_STORE_SOCKET` empty, so the tick's sink is a plain "
     "`LogLedger`, which exposes no `get`; `PoseReader` is therefore bound to "
     "`_no_pose_get`, `latest()` answers None, `HeadPoseMotion.shift()` is "
     "(0.0, 0.0) and `bump()` is never called -- so "
     "`head_positions_since_seen` stays 0 and `VIEWPOINTS == 1` for the life of "
     "ANY replay, however the live tick behaves. (`tick.py` is cited here by "
     "SYMBOL and not by line on purpose: those two sites are in a file under "
     "active edit, and a line number into one is a guess by the time it is "
     "read.) The viewpoint clause is an OBJECT rule (caveat 4) and "
     "`person.leave` has no viewpoint condition, which is what R5 asserts "
     "instead -- not a weakened version of this one."),
    ("the object rules: ramp +0.25, admit 0.35, forget < 0.10",
     "rules 1, the object rows",
     "NOTHING DETECTS AN OBJECT THIS SLICE (Part D). `persistence.py` implements "
     "all three and `tests/rules/` covers them as functions; no recorded frame "
     "sequence exercises them, and a person sequence must not be used to, "
     "because caveat 4 is precisely that these are not the person rules."),
    ("ANON_THETA 0.48 is the right bar",
     "rules 5, `ANON_THETA` (persons.py:40-42)",
     "NEEDS LABELLED FACES. The seed is untuned with a 0.38-0.5 bracket and there "
     "is no labelled set on this box to tune it on; a replay can show the pid "
     "count it produced, which is evidence, not an assertion. "
     "CORRECTED 2026-09-25 (task 111 A.3): SETTLED, AND NOT BY A REPLAY. The "
     "sentence before this one is the 2026-09-12 state. results 36 Part F "
     "measured the distribution on 2026-09-13T21:57:46Z from a frozen copy of "
     "the live table (bench/36/gx10-1/cosine_distribution.py), labelled by "
     "Ryan's own enrolled bank and the repair's merges rather than by a "
     "labelling session, and F.3 found that NO bar separates the populations: "
     "at 0.40, 15 of 68 phantoms match him; at 0.55 and 0.60 none do and 26 "
     "then 28 of his own 34 re-mints are refused. The ruling at results "
     "36:1359 is that 0.48 is 'not a tuning waiting to happen: a number the "
     "evidence does not support changing'. This row stays in CANNOT_ASSERT "
     "because a REPLAY still cannot assert it -- the question is closed, the "
     "assertion is still not one a recorded sequence can make."),
)


def assert_rules(observer: RunObserver, wakes: list[dict[str, Any]],
                 *, sequence: Sequence,
                 expect: dict[str, Any] | None = None) -> list[Check]:
    """The four the brief names, on what the code actually implements.

    Each check names the `docs/rules/perception.md` row it comes from. Where the
    brief's wording is the OBJECT rule, the check asserts the PERSON rule and
    says so on the row -- caveat 4, and results 31 B.2.0: "the rules file wins".
    """
    checks: list[Check] = []
    rows = observer.rows
    events = observer.events
    enters = [e for e in events if e["type"] in (PERSON_ENTER, PERSON_REAPPEAR)]
    leaves = [e for e in events if e["type"] == PERSON_LEAVE]

    # ---- R1: people do NOT ramp ----------------------------------------
    first_seen_persistence: dict[str, float] = {}
    for row in rows:
        for r in row[ROOM_ROSTER]:
            first_seen_persistence.setdefault(r["key"], r[ROSTER_PERSISTENCE])
    bad = {k: v for k, v in first_seen_persistence.items() if v is not None and v < 1.0}
    if not first_seen_persistence:
        checks.append(Check(
            "R1 people do not ramp: 1.0 on the first sighting",
            "rules 1, `Linear decay, people` + caveat 4 "
            "(RRRobot `service/app/room_model.py:84,613,642`)",
            "not-exercised",
            "no person entity appeared in this sequence, so there was no first "
            "sighting to check. The brief's 'admit after the ramp' is the OBJECT "
            "rule (+0.25 per sighting, admit 0.35); people are set to 1.0."))
    else:
        checks.append(Check(
            "R1 people do not ramp: 1.0 on the first sighting",
            "rules 1, `Linear decay, people` + caveat 4 "
            "(RRRobot `service/app/room_model.py:84,613,642`)",
            "fail" if bad else "pass",
            (f"{len(bad)} entit{'y' if len(bad) == 1 else 'ies'} entered the room "
             f"model below 1.0: {bad}" if bad else
             f"every one of {len(first_seen_persistence)} person entities was at "
             f"persistence 1.0 on its first sighting; none started at 0.25 and "
             f"none needed a second sighting to cross 0.35. "
             f"THE BRIEF'S 'admit after the ramp' IS THE OBJECT RULE (caveat 4); "
             f"the person admission rule is R2."),
            {"first_persistence": first_seen_persistence}))

    # ---- R2: admission IS the ledger's mint floor -----------------------
    #
    # TASK 35 PART B.1 REPLACED THIS CHECK, because the rule it asserted no
    # longer exists: there is no 3.0 s unknown-enter hold, and there is no
    # constant in `people.py` to import for one. A track becomes a person in
    # `entities` on the evidence the anonymous ledger needs to mint its pid --
    # `persons.MINT_FRAMES` consistent hits within `persons.MINT_WINDOW_S` --
    # and nothing else.
    #
    # WHAT IS ASSERTED, AND WHY IT IS ABOUT BIRTHS AND NOT ABOUT ROWS. The
    # floor gates the BIRTH of an `entities` row. An existing row keeps being
    # sighted through whatever the ledger calls the face afterwards, because
    # rules 5's "token churn on one live track migrates the entity" is the
    # 2026-07-11 phantom-flap fix and outranks this one -- and a migration is
    # visible here, at tick 251 of `34-c3-one-person`, where one human's key
    # moves to an `anon:<id>` the ledger has not minted YET (it mints that
    # same string a few frames later; rules 5 makes the provisional id become
    # the pid). Asserting "no roster row ever carries an unminted pid" would
    # be asserting the wrong rule, and it fails on that honest migration. So:
    #
    #   a. no roster row is ever keyed `tr:<track_id>` and no unnamed row is
    #      ever pid-less -- the signature of a face admitted on a timer with
    #      no ledger evidence at all;
    #   b. a key that APPEARS on the roster with an unminted pid must be
    #      accounted for by a key that vanished on the same tick (a
    #      migration). An unaccounted appearance is a birth, and a birth
    #      needs the mint;
    #   c. the delay from an entity's first sighting to its `person.enter` is
    #      inside the mint window, because the evidence has to be gathered
    #      inside it.
    #
    # (c) is measured from the roster's `present_s`, which is also the key the
    # old check got wrong -- see `RunObserver`.
    first_seen_t: dict[str, float] = {}
    keyless: list[dict[str, Any]] = []
    unearned: list[dict[str, Any]] = []
    previous: set[str] = set()
    for row in rows:
        minted = set(row.get("minted") or ())
        here = {r["key"] for r in row[ROOM_ROSTER]}
        for r in row[ROOM_ROSTER]:
            if r.get(ROSTER_PRESENT_S) is not None:
                first_seen_t.setdefault(r["key"], row["t"] - float(r[ROSTER_PRESENT_S]))
            if r["identity"]:
                continue                      # a named row is section 2's entry
            key = str(r["key"])
            on_rung = key.startswith("tr:")
            if on_rung and r["pid"]:
                # `people.entity_key` returns `tr:<track_id>` ONLY when
                # `track.pid` is falsy, so this means the key and the pid came
                # apart in the writer. Today's writer cannot produce it, which
                # is why it is worth asserting rather than assuming.
                keyless.append({"i": row["i"], "t": row["t"], "key": r["key"],
                                "pid": r["pid"],
                                "why": "a `tr:` key carrying a pid"})
            elif not on_rung and not r["pid"]:
                keyless.append({"i": row["i"], "t": row["t"], "key": r["key"],
                                "why": "pid-less and not on the `tr:` rung"})
        gone = previous - here
        appeared = [r for r in row[ROOM_ROSTER]
                    if r["key"] not in previous and not r["identity"]
                    # TASK 113 B.3: a `tr:<track>` row's appearance is the RUNG,
                    # not a birth needing the mint. The mint is accounted for one
                    # rekey later, when `anon:<pid>` appears and this key vanishes
                    # in the same tick -- which the gone/appeared arithmetic below
                    # already reads as a migration.
                    and not str(r["key"]).startswith("tr:")
                    and (r["pid"] or "?") not in minted]
        if len(appeared) > len(gone):
            unearned.extend({"i": row["i"], "t": row["t"], "key": r["key"],
                             "pid": r["pid"], "vanished_same_tick": sorted(gone)}
                            for r in appeared[len(gone):])
        previous = here
    delays = []
    for e in enters:
        if e["key"] in first_seen_t:
            delays.append((e["key"], round(e["t"] - first_seen_t[e["key"]], 3)))
    late = [d for d in delays if d[1] > MINT_WINDOW_S + 0.001]
    bad = keyless[:5] + unearned[:5] + late[:5]
    # TASK 113 B.3 MOVED THE RULE THIS CHECK ENCODES, so the name moved with it.
    # Admission is no longer the mint's: a track reaches `entities` on the
    # TRACKER's evidence, keyed `tr:<track_id>` with no pid, and only the PID
    # waits for `MINT_FRAMES` hits in `MINT_WINDOW_S` -- and, since B.3, for a
    # bbox that has been seen to move. A check whose NAME says the old rule is
    # the "instrument encoding the pre-change world" fault with the definition
    # written on its face, so it says the new one.
    name = (f"R2 admission: a person reaches `entities` on the tracker's "
            f"evidence and a PID on the ledger's mint evidence "
            f"({MINT_FRAMES} hits / {MINT_WINDOW_S} s)")
    rule = ("rules 5, `Mint` (`persons.py:56-60,278-286,335-348`) and `Room-model "
            "keying` (`people.entity_key`); task 35 Part B.1 made the mint the "
            "admission floor and task 113 B.3 took admission back off it, so the "
            "two evidences are named separately")
    if not enters:
        checks.append(Check(name, rule, "not-exercised",
                            "no `person.enter` was emitted in this sequence."))
    else:
        checks.append(Check(
            name, rule, "fail" if bad else "pass",
            (f"admitted with no evidence of any kind -- rows off the `tr:` rung "
             f"and pid-less, or on it and carrying a pid {keyless[:5]}, rows "
             f"born unminted {unearned[:5]}, enters later "
             f"than the mint window {late[:5]}" if bad else
             f"{len(enters)} enter event(s). In all {len(rows)} ticks every "
             f"unnamed roster row was either on the `tr:<track_id>` rung with no "
             f"pid (B.3's designed admission) or carried a pid, "
             f"and every anonymous key that appeared on the roster was either "
             f"already minted or a migration of a key that vanished on the same "
             f"tick -- no row was born without the {MINT_FRAMES}-in-"
             f"{MINT_WINDOW_S} s evidence. Delay from first sighting to enter "
             f"{[d[1] for d in delays]} s, each inside the {MINT_WINDOW_S} s "
             f"mint window. There is no separate enter hold left to measure."),
            {"delays_s": delays, "keyless_rows": keyless[:20],
             "born_unminted": unearned[:20]}))

    # ---- R3: n_present right at every step -----------------------------
    #
    # THE ARITHMETIC IS UNCHANGED FROM THE CHECK THAT FAILED (task 35 Part
    # B.3): membership is still re-derived from each roster row's PUBLISHED
    # `last_seen_age_s` against rules 1's 4.0 s grace, which is what a consumer
    # holding the row can do. What was added is the second clause -- the row's
    # own `in_view` flag must agree with that re-derivation -- because the fix
    # is that the count, the flag and the age are one pass and one
    # measurement, and a check that only compared two of the three would not
    # see the third come apart.
    inconsistent = []
    flag_disagrees = []
    for row in rows:
        if row[ROOM_N_PRESENT] is None:
            continue
        in_view = [r for r in row[ROOM_ROSTER]
                   if r[ROSTER_LAST_SEEN_AGE_S] is not None
                   and r[ROSTER_LAST_SEEN_AGE_S] <= IN_VIEW_GRACE_S]
        unknowns = sum(1 for r in in_view if not r["identity"])
        named = len({r["identity"] for r in in_view if r["identity"]})
        if (row[ROOM_N_PRESENT] != row["people"] + row[ROOM_UNKNOWNS]
                or row[ROOM_UNKNOWNS] != unknowns or row["people"] != named):
            inconsistent.append({"i": row["i"], "t": row["t"],
                                 "published": [row["people"], row[ROOM_UNKNOWNS],
                                               row[ROOM_N_PRESENT]],
                                 "roster_says": [named, unknowns, named + unknowns]})
        for r in row[ROOM_ROSTER]:
            if r.get(ROSTER_IN_VIEW) is None or r[ROSTER_LAST_SEEN_AGE_S] is None:
                continue
            if bool(r[ROSTER_IN_VIEW]) != (r[ROSTER_LAST_SEEN_AGE_S] <= IN_VIEW_GRACE_S):
                flag_disagrees.append({"i": row["i"], "t": row["t"],
                                       "key": r["key"], "in_view": r[ROSTER_IN_VIEW],
                                       "age_s": r[ROSTER_LAST_SEEN_AGE_S]})
    bad3 = inconsistent or flag_disagrees
    checks.append(Check(
        "R3 n_present == named + unknowns in view, at every step",
        "rules 1, `In-view grace` 4.0 s; rules 5, `Occupancy`; rules 13 "
        "(`room_now.n_present`, read by `brain/turn/gates.py:481`)",
        "fail" if bad3 else "pass",
        (f"{len(inconsistent)} of {len(rows)} ticks published an n_present the "
         f"roster does not support: {inconsistent[:5]}; "
         f"{len(flag_disagrees)} roster row(s) whose `in_view` flag and "
         f"published age disagree: {flag_disagrees[:5]}" if bad3 else
         f"all {len(rows)} ticks: the published `people`/`unknowns`/`n_present` "
         f"equal the roster's named and unnamed entities within the 4.0 s "
         f"in-view grace, AND every roster row's `in_view` flag equals the same "
         f"grace applied to its own published `last_seen_age_s` -- the count, "
         f"the flag and the age are one occupancy pass at one instant. "
         f"Distinct values seen: "
         f"{sorted({r[ROOM_N_PRESENT] for r in rows if r[ROOM_N_PRESENT] is not None})}"),
        {"bad": inconsistent[:20], "flag_disagrees": flag_disagrees[:20]}))

    # ---- R3b: against the labelled expectation, when there is one ------
    checks.append(_expectation_check(rows, expect, sequence))

    # ---- R4: the dwell wake, once --------------------------------------
    dwell = [w for w in wakes if str(w.get("kind", "")).endswith(":dwell")]
    per_pid: dict[str, int] = {}
    for w in dwell:
        per_pid[w.get("pid") or "?"] = per_pid.get(w.get("pid") or "?", 0) + 1
    repeats = {k: v for k, v in per_pid.items() if v > 1}
    too_early = [w for w in dwell if float(w.get("dwell_s") or 0) < ANON_WAKE_DWELL_S]
    delivered = [w for w in wakes if w.get("delivered")]
    problems = []
    if repeats:
        problems.append(f"more than one wake for a pid: {repeats}")
    if too_early:
        problems.append(f"wake(s) minted under {ANON_WAKE_DWELL_S} s of dwell: "
                        f"{[(w['pid'], w['dwell_s']) for w in too_early]}")
    if delivered:
        problems.append(f"{len(delivered)} wake(s) reported DELIVERED; nothing may "
                        f"speak in this task")
    if not dwell:
        # Task 35 Part B: `present_s`, the key the payload actually carries
        # (the old `present_duration_s` read None on every row and this max
        # was always 0.0, which made the "nobody dwelled long enough" branch
        # say so on no evidence).
        longest = max((r[ROSTER_PRESENT_S] or 0.0)
                      for row in rows for r in row[ROOM_ROSTER]) if any(
                          row[ROOM_ROSTER] for row in rows) else 0.0
        checks.append(Check(
            "R4 one dwell wake per person, at 20 s",
            "rules 5, `One wake per person` (`persons.py:72,359-369`); rules 7, "
            "`unknown:<pid>:dwell`",
            "not-exercised" if longest < ANON_WAKE_DWELL_S else "fail",
            (f"no person dwelled {ANON_WAKE_DWELL_S} s in this sequence "
             f"(longest continuous presence {longest:.1f} s), so the wake was "
             f"never due. A sequence that exercises this rule must hold one "
             f"person in frame for at least {ANON_WAKE_DWELL_S} s."
             if longest < ANON_WAKE_DWELL_S else
             f"a person was present {longest:.1f} s and NO wake was minted"),
            {"longest_presence_s": round(longest, 3)}))
    else:
        checks.append(Check(
            "R4 one dwell wake per person, at 20 s",
            "rules 5, `One wake per person` (`persons.py:72,359-369`); rules 7, "
            "`unknown:<pid>:dwell`",
            "fail" if problems else "pass",
            "; ".join(problems) if problems else
            (f"{len(dwell)} dwell wake(s), one per pid ({sorted(per_pid)}), each "
             f"minted at dwell_s "
             f"{[round(float(w['dwell_s']), 1) for w in dwell]} >= "
             f"{ANON_WAKE_DWELL_S}; every one recorded `delivered: false` "
             f"(no wake transport for a second process, results 31 B.3.9, and "
             f"presence wakes are disarmed brain-side for this task)."),
            {"wakes": dwell}))

    # ---- R5: forget after absence --------------------------------------
    last_seen_t: dict[str, float] = {}
    for row in rows:
        for r in row[ROOM_ROSTER]:
            if r[ROSTER_LAST_SEEN_AGE_S] is not None:
                last_seen_t[r["key"]] = row["t"] - float(r[ROSTER_LAST_SEEN_AGE_S])
    floor = PERSON_TTL_S + PERSON_LEAVE_HOLD_S
    delays = [(e["key"], round(e["t"] - last_seen_t.get(e["key"], e["t"]), 3))
              for e in leaves]
    early = [d for d in delays if d[1] < floor - 0.5]
    # TASK 113 B.3: A KEY CAN STOP BEING SIGHTED BY REKEY, WHICH IS NOT ABSENCE.
    #
    # Every person now enters on the `tr:<track_id>` rung and is rekeyed to
    # `anon:<pid>` when the ledger mints them. The rung key then never appears
    # again and never emits a `person.leave` -- because the person did not
    # leave, their row moved. On `34-c3-enter-dwell-leave` that read as
    # `absent longer than 42.0 s and never forgotten: [('tr:83ec56', 122.126)]`
    # while R4 passed with a dwell wake for pid `139e06`: the same human, both
    # of their keys, one of them accused of never going home.
    #
    # THE CARVE-OUT IS AS NARROW AS THE FACT. Only a `tr:` key, and only on a
    # tick where some other key APPEARED to take its place. A rung key that
    # stops being sighted with nothing replacing it is still the forget fault,
    # and B.3 made that the COMMON case rather than a rare one -- a face that
    # never moves never mints, so it lives and dies on the rung. Excusing every
    # `tr:` key would delete the assertion exactly where it now matters most.
    migrated: set[str] = set()
    previous_keys: set[str] = set()
    for row in rows:
        here = {r["key"] for r in row[ROOM_ROSTER]}
        if here - previous_keys:
            migrated.update(k for k in previous_keys - here
                            if str(k).startswith("tr:"))
        previous_keys = here
    # A key that stopped being sighted but never left, and had time to.
    never_left = []
    end_t = rows[-1]["t"] if rows else 0.0
    left_keys = {e["key"] for e in leaves}
    for key, seen_at in last_seen_t.items():
        if (key not in left_keys and key not in migrated
                and (end_t - seen_at) > floor + 2.0):
            never_left.append((key, round(end_t - seen_at, 3)))
    if not leaves and not never_left:
        headroom = round(end_t - max(last_seen_t.values()), 3) if last_seen_t else 0.0
        checks.append(Check(
            "R5 forget after absence, with NO viewpoint condition",
            "rules 1, `Forget threshold, people` "
            "(RRRobot `service/app/room_model.py:85,1350-1358`), "
            f"re-derived TTL {PERSON_TTL_S} s (results 31 B.2.3); rules 5's "
            f"{PERSON_LEAVE_HOLD_S} s leave hold",
            "not-exercised",
            (f"no person was absent long enough: the recording ends {headroom} s "
             f"after the last sighting and the rule needs age > {PERSON_TTL_S} s "
             f"AND persistence < {PERSON_FORGET_TH}, then a "
             f"{PERSON_LEAVE_HOLD_S} s hold -- {floor} s in all. A sequence that "
             f"exercises it must keep recording {floor} s after the person "
             f"leaves frame."
             if last_seen_t else
             "no person entity appeared in this sequence.")))
    else:
        problems = []
        if early:
            problems.append(f"person.leave sooner than {floor} s after the last "
                            f"sighting: {early}")
        if never_left:
            problems.append(f"absent longer than {floor} s and never forgotten: "
                            f"{never_left} -- this is the shape of the "
                            f"fourteen-hour fault (caveat 8) and of the viewpoint "
                            f"clause caveat 4 removes")
        checks.append(Check(
            "R5 forget after absence, with NO viewpoint condition",
            "rules 1, `Forget threshold, people` "
            "(RRRobot `service/app/room_model.py:85,1350-1358`), "
            f"re-derived TTL {PERSON_TTL_S} s (results 31 B.2.3); rules 5's "
            f"{PERSON_LEAVE_HOLD_S} s leave hold",
            "fail" if problems else "pass",
            "; ".join(problems) if problems else
            (f"{len(leaves)} person.leave event(s), each {[d[1] for d in delays]} s "
             f"after that person's last sighting, against the floor of "
             f"{floor} s (age > {PERSON_TTL_S} s and persistence < "
             f"{PERSON_FORGET_TH}, then the {PERSON_LEAVE_HOLD_S} s hold). "
             f"Emitted on a one-viewpoint sequence, which is caveat 4's point: "
             f"`person.leave` has no viewpoint clause, so a person who walks out "
             f"is forgotten even though `head_positions_since_seen` never "
             f"increments ON A REPLAY -- the replayed tick's sink is a "
             f"`LogLedger` with no `get`, so `PoseReader` falls to "
             f"`_no_pose_get` and `Viewpoints.bump()` is never called. NOT 'can "
             f"never increment on this slice': task 38 E.2 gave that counter a "
             f"caller on the live tick, and this sentence said otherwise until "
             f"274 step 6."
             + (f" {len(migrated)} `tr:` rung key(s) were rekeyed rather than "
                f"forgotten and are not counted as absences: {sorted(migrated)}"
                if migrated else "")),
            {"delays_s": delays}))

    # ---- the ones that cannot be asserted at all -----------------------
    #: Prefixed, because `name` and `rule` are this function's own working
    #: variables for the check it is building at the time (task 112 C.7).
    for cannot_name, cannot_rule, why in CANNOT_ASSERT:
        checks.append(Check(cannot_name, cannot_rule, "cannot-assert", why))
    return checks


def _spans(expect: dict[str, Any]) -> str:
    return ", ".join(f"{s.get('from_s')}-{s.get('to_s')}s: {s.get(ROOM_N_PRESENT)}"
                     for s in expect["spans"])


def _expectation_check(rows: list[dict[str, Any]], expect: dict[str, Any] | None,
                       sequence: Sequence) -> Check:
    """`n_present` against what the operator labelled, span by span.

    R3 proves the published number is the model's own; this proves the model's
    own number is the ROOM's. The two are different claims and only a human who
    was there can supply the second, which is why the label is a file the
    capture writes (`expect.json`) and not something inferred here.
    """
    rule = ("the brief, C.3: \"`n_present` right at every step\"; "
            "`expect.json` beside the sequence")
    if not expect or not expect.get("spans"):
        return Check(
            "R3b n_present against the labelled room", rule, "cannot-assert",
            f"no {EXPECT_NAME} beside {sequence.dir}. What n_present SHOULD be is "
            f"ground truth about the room, which only the person who cued the "
            f"capture has; R3's internal-consistency check stands on its own and "
            f"is not a substitute. Write "
            f"{{\"spans\": [{{\"from_s\": 0, \"to_s\": 12, \"n_present\": 0}}]}} "
            f"to {sequence.dir / EXPECT_NAME} and re-run.")
    bad = []
    checked = 0
    for span in expect["spans"]:
        lo, hi = float(span["from_s"]), float(span["to_s"])
        want = span.get(ROOM_N_PRESENT)
        for row in rows:
            if not (lo <= row["t"] <= hi) or row[ROOM_N_PRESENT] is None:
                continue
            checked += 1
            if want is not None and row[ROOM_N_PRESENT] != want:
                bad.append({"t": row["t"], "want": want, "got": row[ROOM_N_PRESENT],
                            "note": span.get("note", "")})
    return Check(
        "R3b n_present against the labelled room", rule,
        "fail" if bad else ("not-exercised" if not checked else "pass"),
        (f"{len(bad)} of {checked} labelled ticks disagreed: {bad[:5]}" if bad else
         f"all {checked} ticks inside the labelled spans published the n_present "
         f"the label names ({_spans(expect)})"
         if checked else "the labelled spans cover none of the replayed ticks"),
        {"bad": bad[:20]})


def render(checks: list[Check]) -> str:
    """The table a human reads. One line per check, the detail under it."""
    mark = {"pass": "PASS", "fail": "FAIL", "not-exercised": "n/e",
            "cannot-assert": "----"}
    out = []
    for c in checks:
        out.append(f"[{mark.get(c.status, c.status):4}] {c.name}")
        out.append(f"        rule: {c.rule}")
        if c.detail:
            out.append(f"        {c.detail}")
    return "\n".join(out)


__all__ = [
    "CANNOT_ASSERT", "EXPECT_NAME", "FRAMES_DIR", "MANIFEST_NAME",
    "MANIFEST_VERSION", "META_NAME", "SEQUENCE_ROOT",
    "Check", "RecorderCounters", "RecordingIngest", "RecordingWakeSink",
    "ReplayClock", "ReplayFetcher", "RunObserver", "Sequence",
    "SequenceRecorder", "assert_rules", "render",
]
