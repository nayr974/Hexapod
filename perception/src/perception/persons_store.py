"""The anonymous ledger, made durable. Task 32 Part A.2.

WHAT THIS FIXES, IN RYAN'S WORDS. Perception forgets everyone the moment it
restarts, so it re-greets a room it has already met. The brief (task 32 Part
A.2): "The anonymous ledger persists: what `state/persons.json` held in the old
service (rules 13) lives in `face_prototypes` and the person rows, loaded at
tick start and saved on the 60 s consolidate pass and at stop. This is also task
31 Part E's first gate: a perception restart no longer forgets the room, so it
does not re-greet it."

WHAT ACTUALLY STOPS THE RE-GREET, AND IT IS NOT THE VECTORS. The wake is
`unknown:<pid>:dwell`, fired once per person at 20 s of dwell and never again
until `ABSENT_RESET_S` (3600 s) of absence clears it (rules 5, "One wake per
person"; `persons.Person.touch`). So three things have to survive a restart
together:

  * the **prototypes**, or the same face mints a NEW pid and "once per person"
    is once per process;
  * **`wake_fired`** and `wake_fired_at`, or the same pid is greeted again;
  * **`last_seen`** and **`visit_start`**, or the 3600 s absence reset and the
    20 s dwell clock both restart from the restart instead of from the room.

All three are here. Only the first is in `face_prototypes`; the other two have
nowhere to live in that table or on an `entities` row -- see THE THIRD ROW
below.

THE CLOCK IS THE WHOLE OF THE TRICK. Every timestamp inside `AnonLedger` is
`time.monotonic()`: the box's uptime, which means nothing to the next process
and resets on a reboot. Every timestamp in the store is UTC ISO 8601 with
milliseconds (`docs/contracts/store.md`, "All timestamps are ..."). So the save
converts monotonic to wall through the one pair of readings it took --
`wall - (mono_now - t)` -- and the load converts back the same way. A person
last seen three hours ago comes back with a monotonic `last_seen` three hours
behind this process's `now`, which is what makes `touch`'s "> 3600 s clears
`wake_fired`" fire on their next sighting exactly as it would have in a process
that never died. The conversion is lossy at the millisecond, which is the ISO
format's resolution and nothing reads a prototype's `ts` as a gate; the
EMBEDDINGS are bit-identical and a test pins that, because they are the thing a
cosine is taken against.

THE THIRD ROW: `state.perception.persons`. `face_prototypes` holds the bank and
`entities.face_person_id` holds the pid, and between them there is nowhere to
put `wake_fired`. Nor should there be: the task 31 B.6 ACL lets perception write
exactly `kind`, `label`, `x`, `y`, `z`, `yaw`, `frame`, `last_seen`,
`confidence`, `source` and (on a person) `face_person_id` -- those columns are
the ROOM RENDER's, written by `perception/room.py` every few seconds, and
`wake_fired` is not a fact about the roster. The ACL does allow `state` keys
under the `perception.` prefix, and one `state` row holding the per-person
fields is what `state/persons.json` was in the old service minus its vectors
(rules 13). So: vectors in `face_prototypes`, pid on the person row, visit and
wake state in one `state` row, no fifth store method and no column the ACL
refuses.

THE 14-DAY DROP IS ENFORCED AT THE READ, BECAUSE THE STORE HAS NO DELETE.
Migration 0011's header left this open: "the store's four methods are `get`,
`set`, `append`, `query`, there is no `delete`, and `acl.py` refuses a fifth
method rather than passing it through ... whoever reaps the rows is a decision
task 32 Part A.2 has to make". The decision is: **nobody reaps them; the loader
does not load them.** `load` asks for `face_prototypes` with
`where={"last_seen": {">=": <14 days ago>}}`, which is precisely the range scan
`face_prototypes_last_seen` was indexed for, and a person whose row is older
than that is never reconstructed -- the same drop `AnonLedger.consolidate`
already performs in memory (`now - person.last_seen > TTL_S`), applied to the
durable copy at the only moment it matters.

Why not a tombstone or an overwrite: there is no tombstone column on this table
(0011 declared none), `embedding` is `NOT NULL` with `CHECK (length = 2048)` so
a row cannot be blanked, and writing a zero vector to mean "deleted" would put a
lie in a column whose only consumer is a cosine. Why not add a `delete` method:
the ACL's own rule is that an unknown method is refused rather than passed
through, and `Store.day_boundary` is documented as "Deletes nothing" -- the
store deletes nothing anywhere, and `grep -rn "DELETE FROM" brain/ mind/`
returns nothing at all. One table's expiry is not the place to introduce
deletion to this system.

WHAT IT COSTS TO LEAVE THEM. A person is at most `K_PROTOTYPES` = 12 rows of
2048 bytes plus overhead, so about 25 KB of never-read rows per person ever
minted and then unseen for a fortnight. A thousand strangers is 25 MB. That is
recorded rather than hidden, and the day it matters the answer is a brain-side
compaction job with the database open in-process -- a task, not a socket method.

NOTHING HERE MAY COST A TICK. Every call is wrapped: the save is invoked from
`AnonLedger`'s consolidate hook, which catches, and each store call is itself
guarded, because `StoreSocketLedger.set` swallows and counts its own transport
failures but `Store.set` (in-process, in a test) raises. A ledger that cannot be
saved is a warning line and a counter, never a dropped frame.
"""

from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

from .persons import K_PROTOTYPES, TTL_S, AnonLedger, Person, Prototype

log = logging.getLogger(__name__)

#: `docs/contracts/store.md`: "`writer` is the process or module name". The
#: ledger's rows are this module's, not `perception.room`'s.
WRITER = "perception.persons"

#: The one `state` key. Under the `perception.` prefix the task 31 B.6 ACL
#: allows (`acl.PERCEPTION`), and named for what it replaces: the old service's
#: `state/persons.json` (rules 13).
PERSONS_STATE_KEY = "perception.persons"

#: The payload's shape version, so a later slice reading an older row knows
#: what it is holding. Bumped when a field changes meaning, never when one is
#: added.
STATE_VERSION = 1

#: `entities` key for an un-named person: rules 5's "`id:<name>` else
#: `anon:<pid>` else `tr:<track_id>`", which is exactly what
#: `people.entity_key` produces for a pid with no label -- so the ledger and
#: the room model write the SAME row for the same human being, and enrolment
#: (Part B) rekeys one row rather than creating a second.
ANON_KEY_PREFIX = "anon:"

#: 512 float32 -- `embed_faces.EMBEDDING_DIM` -- little-endian, which is what
#: migration 0011's `CHECK (length(embedding) = 2048)` counts.
EMBEDDING_BYTES = 512 * 4
EMBEDDING_DTYPE = "<f4"

#: How stale a slot's stored `last_seen` may get before it is rewritten for
#: that reason alone. A slot whose vector, bucket, quality and `ts` are all
#: unchanged is not written again -- the same "do not write what nobody decides
#: on" rule `room.RoomStage._signature_of` keeps -- but `last_seen` is what the
#: 14-day read filter tests, so it cannot be left behind forever. An hour of
#: slack is 0.3 % of the TTL and turns a bank nobody has touched from twelve
#: writes a minute into twelve writes an hour.
LAST_SEEN_REFRESH_S = 3600.0

#: The ceiling on one load. `K_PROTOTYPES` per person; 500 people is the same
#: ceiling `gallery.load_gallery` uses for `entities`.
PROTOTYPE_LIMIT = 500 * K_PROTOTYPES

#: THE CEILING ON THE EXPIRED-SIDE COUNT (task 112 C.12).
#:
#: `record["expired"]` used to count only the banks `_person_from` refuses in
#: memory, and the TTL's real drop happens one level earlier -- the load's query
#: asks for `last_seen >= cutoff`, so an expired bank's rows never arrive and
#: nothing incremented. The loader therefore reported `expired: 0` whether
#: nothing had been dropped or EVERYTHING had, which is exactly how 2026-09-27's
#: fixture failure stayed invisible: six banks vanished at the cutoff and the
#: loader's own record said nothing had expired. A convincing zero on the
#: instrument's own report.
#:
#: The count is bounded because NOBODY REAPS THESE ROWS (0011's header: the
#: store's four methods are `get`, `set`, `append`, `query`, there is no
#: `delete`, and `acl.py` refuses a fifth), so the expired side grows without
#: limit for the life of the store and an unbounded scan at every brain start
#: would grow with it. Past the cap the record says so rather than reporting the
#: cap as a population -- a cap read as a count is the fault this file's own
#: history is full of. Twice PROTOTYPE_LIMIT: enough that hitting it is news.
EXPIRED_SCAN = 2 * PROTOTYPE_LIMIT


def person_entity_key(pid: str) -> str:
    return f"{ANON_KEY_PREFIX}{pid}"


def pid_from_entity_key(key: str) -> str | None:
    return key[len(ANON_KEY_PREFIX):] if key.startswith(ANON_KEY_PREFIX) else None


def slot_key(person_key: str, index: int) -> str:
    """Migration 0011's key: `"<person entity key>#<index>"`."""
    return f"{person_key}#{int(index)}"


def iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def parse_iso(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def bucket_text(bucket: Any) -> str:
    """`(bri, yaw, roll)` -> `"<bri>,<yaw>,<roll>"` (store.md's spelling)."""
    try:
        return ",".join(str(int(v)) for v in bucket)
    except (TypeError, ValueError):
        return ""


def parse_bucket(text: Any) -> tuple[int, int, int]:
    """The inverse. A row written by hand or by an older build gets the
    bucket `prototype_bucket` gives a crop with nothing measured."""
    try:
        parts = [int(p) for p in str(text).split(",")]
    except (TypeError, ValueError):
        return (-1, 0, 0)
    return (parts[0], parts[1], parts[2]) if len(parts) == 3 else (-1, 0, 0)


def vector_bytes(vector: Any) -> bytes | None:
    """One prototype -> the 2048 bytes the column holds, or None if it is not
    512 float32. The CHECK would refuse a short write anyway; refusing it here
    keeps the refusal in a place that can say which person it was."""
    import numpy as np

    arr = np.asarray(vector, dtype=np.float32).reshape(-1)
    if arr.size * 4 != EMBEDDING_BYTES:
        return None
    return np.ascontiguousarray(arr, dtype=EMBEDDING_DTYPE).tobytes()


def vector_from_bytes(raw: Any):
    """The inverse, for every shape a store can hand back.

    `bytes` in process, `{"$b64": ...}` off a socket reply nobody decoded
    (`brain/store/server.py`'s wire form), or a list of floats from a stub.
    """
    import numpy as np

    if raw is None:
        return None
    if isinstance(raw, Mapping) and "$b64" in raw:
        raw = base64.b64decode(str(raw["$b64"]))
    if isinstance(raw, (bytes, bytearray, memoryview)):
        buf = bytes(raw)
        if len(buf) != EMBEDDING_BYTES:
            return None
        return np.frombuffer(buf, dtype=EMBEDDING_DTYPE)
    arr = np.asarray(raw, dtype=np.float32).reshape(-1)
    return arr if arr.size * 4 == EMBEDDING_BYTES else None


def _resolve_retired(pid: str, retired: Mapping[str, str]) -> str:
    """The pid a retired pid's state belongs to, following chains, cycle-safe.

    `merged` is written by `AnonLedger.merge_into`, by `AnonLedger.consolidate`
    and by the task 35 Part C.2 repair script, none of which promises a single
    hop: a pid merged into a pid that is later merged into a third is two.
    `""` and `None` mean "retired with no survivor" -- the repair's phantom
    branch (`repair_one_bank.py`, `{"into": None}`) -- and resolve to nothing.
    """
    seen = {pid}
    current = pid
    while True:
        nxt = str(retired.get(current) or "")
        if not nxt or nxt in seen:
            return "" if current == pid else current
        seen.add(nxt)
        current = nxt


def _merge_state_fields(keep: Mapping[str, Any],
                        gone: Mapping[str, Any]) -> dict[str, Any]:
    """Fold a retired pid's state entry into the survivor's.

    The field rules are `AnonLedger.merge_into`'s, because this is the same
    merge seen one restart later: `wake_fired` is STICKY (or the person the
    robot has already greeted is greeted again under the surviving pid),
    `first_seen`/`visit_start` take the earlier -- the visit in progress
    started when the person appeared, not when their pid was re-minted --
    `last_seen`/`last_matched` the later, and observations add.
    """
    def earlier(a: Any, b: Any) -> Any:
        pair = [v for v in (a, b) if parse_iso(v) is not None]
        return min(pair, key=lambda v: parse_iso(v)) if pair else (a or b)

    def later(a: Any, b: Any) -> Any:
        pair = [v for v in (a, b) if parse_iso(v) is not None]
        return max(pair, key=lambda v: parse_iso(v)) if pair else (a or b)

    out = dict(keep)
    out["first_seen"] = earlier(keep.get("first_seen"), gone.get("first_seen"))
    out["visit_start"] = earlier(keep.get("visit_start"), gone.get("visit_start"))
    out["last_seen"] = later(keep.get("last_seen"), gone.get("last_seen"))
    out["last_matched"] = later(keep.get("last_matched"), gone.get("last_matched"))
    out["observations"] = (int(keep.get("observations") or 0)
                           + int(gone.get("observations") or 0))
    if gone.get("wake_fired"):
        out["wake_fired"] = True
        out["wake_fired_at"] = earlier(keep.get("wake_fired_at"),
                                       gone.get("wake_fired_at"))
    # TASK 210: the arrival latch is sticky across a merge seen one restart
    # later, exactly as the speaker's is and for the identical reason.
    if gone.get("arrival_wake_fired"):
        out["arrival_wake_fired"] = True
        out["arrival_wake_fired_at"] = earlier(keep.get("arrival_wake_fired_at"),
                                               gone.get("arrival_wake_fired_at"))
    return out


def _carry_state_entries(by_key: dict[str, Mapping[str, Any]],
                         retired: Mapping[str, str]) -> int:
    """TASK 36 PART D.2: A MERGE OR A REPAIR MOVES THE STATE ENTRY WITH THE BANK.

    THE ROWS (results 35 G.4). At the 2026-09-13T20:52Z start
    `persons_store.load` read `wake_fired: 0` of 1 restored with
    `persons_without_state: 1`. Ryan's live pid at the stop was `f1d0c1`; the
    task 35 Part C.2 repair made `450ed9` canonical and wrote
    `merged["f1d0c1"] = {"into": "450ed9"}` into this very `state` row while
    leaving `persons` alone. So `450ed9` had twelve prototypes in
    `face_prototypes` and NO entry here -- and `_person_from` took its
    documented conservative branch and re-armed his dwell wake, twenty seconds
    after the robot had greeted him by name.

    THE GENERAL RULE IT CLOSES: any pid whose bank exists while its pid is
    absent from this row comes back re-armed, which is exactly what a merge or
    a repair that changes the canonical pid produces. It healed by itself on
    the next save -- which is why it had to be fixed rather than watched: a
    defect that heals silently is rediscovered, not remembered.

    Task 35 Part G.2's gate does NOT close this. G withholds the unknown dwell
    wake when the pid is bound to a LABELLED person, so it masks the named
    case (Ryan's) and leaves the unnamed one open: an anonymous pid merged into
    another anonymous pid has no label for the gate to see.

    Mutates `by_key` in place and returns how many entries were carried.
    """
    carried = 0
    for pid in sorted(retired):
        into = _resolve_retired(pid, retired)
        if not into or into == pid:
            continue
        gone = by_key.get(person_entity_key(pid))
        if gone is None:
            continue
        keep_key = person_entity_key(into)
        keep = by_key.get(keep_key)
        if keep is None:
            fields = {k: v for k, v in gone.items()
                      if k not in ("pid", "entity_key", "prototypes")}
            by_key[keep_key] = {**fields, "pid": into, "entity_key": keep_key,
                                "carried_from": pid}
        else:
            by_key[keep_key] = {**_merge_state_fields(keep, gone),
                                "pid": into, "entity_key": keep_key,
                                "carried_from": pid}
        carried += 1
    return carried


class LedgerStore:
    """Load and save one `AnonLedger` through a store-shaped object.

    `store` is whatever has `set(table, key, value, writer=)`,
    `query(table, where=, order=, limit=)` and `get(table, key)`: the tick's
    `StoreSocketLedger`, an in-process `brain.store.Store`, or a stub. The log
    fallback (`tick.LogLedger`) has `set` and no `query`, so it is not usable
    and `available` says so -- a ledger that could be written and never read
    back is worse than one that is not written at all.
    """

    def __init__(self, store: Any, *,
                 wall: Callable[[], float] = time.time,
                 writer: str = WRITER,
                 ttl_s: float = TTL_S) -> None:
        self.store = store
        self._wall = wall
        self.writer = writer
        self.ttl_s = float(ttl_s)
        self._written: dict[str, tuple] = {}
        #: Which person rows have had their pid asserted by THIS process. The
        #: pair (`kind`, `face_person_id`) never changes for a pid, so writing
        #: it once a minute forever would only churn `entities.updated_at` and
        #: `writer` -- and every `entities` write fires the brain's markdown
        #: view hook (`brain/context/views.py`, `VIEW_TABLES`). Not seeded from
        #: `load`, so a fresh process still re-asserts the pid once, and a row
        #: that somehow lost it gets it back at the next restart.
        self._pid_written: set[str] = set()
        self.loads = 0
        self.saves = 0
        self.slots_written = 0
        self.persons_saved = 0
        self.failures = 0
        self.last_load: dict[str, Any] = {}
        self.last_save: dict[str, Any] = {}

    # ---- what this sink can do ------------------------------------------

    @property
    def available(self) -> bool:
        return not self.why

    @property
    def why(self) -> str:
        """Empty when usable; the reason it is not, otherwise."""
        if self.store is None:
            return "no store sink"
        missing = [m for m in ("set", "query", "get")
                   if not callable(getattr(self.store, m, None))]
        if missing:
            return (f"{type(self.store).__name__} has no {', '.join(missing)}: the "
                    "anonymous ledger is not persisted on this run (the store socket "
                    "is absent, so the log fallback is in use)")
        return ""

    def describe(self) -> dict[str, Any]:
        return {
            "writer": self.writer,
            "state_key": PERSONS_STATE_KEY,
            "available": self.available,
            "why": self.why,
            "ttl_days": round(self.ttl_s / 86400.0, 3),
            "loads": self.loads,
            "saves": self.saves,
            "slots_written": self.slots_written,
            "failures": self.failures,
            "load": self.last_load,
        }

    # ---- load ------------------------------------------------------------

    def _expired_banks(self, cutoff: str) -> tuple[int, bool]:
        """How many distinct banks sit BELOW `cutoff`, and whether the scan capped.

        A read failure here returns `(0, False)`: this is a number on a report,
        and it must never be the reason a restart does not restore a face.
        """
        try:
            rows = self.store.query(
                "face_prototypes",
                where={"last_seen": {"<": cutoff}},
                order="last_seen asc",
                limit=EXPIRED_SCAN + 1,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("perception.persons_store: the expired count could not "
                        "be read: %s: %s", type(exc).__name__, exc)
            return 0, False
        capped = len(rows) > EXPIRED_SCAN
        keys = {str(r.get("person_key") or "") for r in rows[:EXPIRED_SCAN]}
        keys.discard("")
        return len(keys), capped

    def load(self, ledger: AnonLedger, now: float) -> dict[str, Any]:
        """Fill `ledger.persons` from the store. Returns what it did.

        `now` is the caller's monotonic reading -- the same one the first tick
        will use -- so every restored timestamp is on that process's clock.
        """
        record: dict[str, Any] = {"loaded": False, "persons": 0, "prototypes": 0,
                                  "expired": 0, "why": self.why}
        if not self.available:
            self.last_load = record
            return record
        wall_now = self._wall()
        cutoff = iso(wall_now - self.ttl_s)

        state: Mapping[str, Any] = {}
        try:
            #: `state_row`, not `row`: `row` is the prototype row this method's
            #: main loop iterates 24 lines below, and one name for the two is the
            #: shape that cost task 113 C.2 a person page (task 112 C.7).
            state_row = self.store.get("state", PERSONS_STATE_KEY)
            payload = ((state_row or {}).get("json")
                       if isinstance(state_row, Mapping) else None)
            if isinstance(payload, Mapping):
                state = payload
        except Exception as exc:  # noqa: BLE001 -- an unreadable row is not an empty one
            record["error"] = f"state: {type(exc).__name__}: {exc}"
            log.warning("perception.persons_store: %s", record["error"])

        try:
            rows = self.store.query(
                "face_prototypes",
                where={"last_seen": {">=": cutoff}},
                order="person_key asc, prototype_index asc",
                limit=PROTOTYPE_LIMIT,
            )
        except Exception as exc:  # noqa: BLE001
            record["error"] = f"face_prototypes: {type(exc).__name__}: {exc}"
            log.warning("perception.persons_store: %s", record["error"])
            self.failures += 1
            self.last_load = record
            return record

        #: TASK 112 C.12: THE BANKS THE CUTOFF EXCLUDED, counted by
        #: `DISTINCT person_key` and not by rows. The field means BANKS and the
        #: table holds up to `K_PROTOTYPES` rows per person, so a row count would
        #: read high by the size of each bank. The complement of the query above,
        #: on the same `face_prototypes_last_seen` index that migration 0011
        #: created for exactly this range scan.
        expired_by_cutoff, expired_capped = self._expired_banks(cutoff)
        if expired_capped:
            record["expired_capped"] = EXPIRED_SCAN

        expired_in_memory = 0
        banks: dict[str, list[Prototype]] = {}
        seen_at: dict[str, float] = {}
        for row in rows:
            vector = vector_from_bytes(row.get("embedding"))
            if vector is None:
                record["bad_rows"] = int(record.get("bad_rows", 0)) + 1
                continue
            key = str(row.get("person_key") or "")
            ts_wall = parse_iso(row.get("first_seen")) or parse_iso(row.get("last_seen"))
            ts = now - (wall_now - ts_wall) if ts_wall is not None else now
            quality = row.get("quality")
            banks.setdefault(key, []).append(Prototype(
                bucket=parse_bucket(row.get("bucket")), vector=vector, ts=ts,
                quality=None if quality is None else float(quality),
            ))
            last = parse_iso(row.get("last_seen"))
            if last is not None:
                seen_at[key] = max(seen_at.get(key, last), last)

        by_key = {str(p.get("entity_key") or person_entity_key(str(p.get("pid")))): p
                  for p in (state.get("persons") or ()) if isinstance(p, Mapping)}
        # TASK 35 PART C.1: WHAT MAKES A MERGE STAY MERGED, WITHOUT A DELETE.
        # The store has none -- see this module's header, which decided "nobody
        # reaps them; the loader does not load them" for the 14-day rule. A
        # retired pid is the same shape of problem and gets the same answer:
        # its `face_prototypes` rows are left exactly where they are, for the
        # 14-day sweep, for the console and for anyone auditing the repair, and
        # THIS LOADER DOES NOT READ THEM. Without this, the next restart would
        # rebuild `anon:7e02e9` out of the store and the ledger would have two
        # banks for Ryan again by the first tick -- which is precisely how task
        # 34 Part C's merge came undone ("nothing keeps a merge merged").
        #
        # The map is restored onto the ledger as well as applied here, so the
        # NEXT save re-publishes it. A retirement that survived one restart and
        # not two is not a retirement.
        #
        # TASK 113 B.0 CORRECTS THIS PARAGRAPH: it was true of `into` and of
        # nothing else. This comprehension takes ONE key out of each stored
        # row, and the seeding below then built a three-field stub, so every
        # other field of the record -- `by`, `had`, `absorbed`, `refused`,
        # `rekeyed` -- was dropped by the READER and overwritten by the next
        # save. `save` (:680) strips only `at` and has always kept the rest; a
        # fix aimed there would have changed nothing.
        retired = {str(pid): str((row or {}).get("into") or "")
                   for pid, row in (state.get("merged") or {}).items()
                   if isinstance(row, Mapping)}
        # TASK 36 PART D.2: THE STATE ENTRY MOVES WITH THE BANK. Counted
        # before the carry, so `state_rows` stays "what the row held".
        state_rows = len(by_key)
        carried = _carry_state_entries(by_key, retired)
        restored: dict[str, Person] = {}
        no_state = 0
        skipped_retired = 0
        for key, prototypes in banks.items():
            pid = pid_from_entity_key(key)
            fields = by_key.get(key)
            if pid is None:
                pid = str((fields or {}).get("pid") or "")
                if not pid:
                    record["bad_rows"] = int(record.get("bad_rows", 0)) + len(prototypes)
                    continue
            if pid in retired:
                skipped_retired += 1
                continue
            if fields is None:
                no_state += 1
            person = self._person_from(pid, prototypes, fields, seen_at.get(key),
                                       now=now, wall_now=wall_now)
            if person is None:
                #: The in-memory half. `expired` below is this PLUS the banks
                #: the query's cutoff excluded, because a reader asking "did the
                #: TTL drop anything" means both and cannot be expected to know
                #: there are two mechanisms.
                expired_in_memory += 1
                continue
            restored[person.pid] = person

        ledger.persons.update(restored)
        # TASK 113 B.0: THE WHOLE RECORD, NOT A THREE-FIELD STUB.
        #
        # This used to seed `{"pid", "into", "restored_from_store"}` and drop
        # `by`, `had`, `absorbed`, `refused` and `rekeyed` -- and because
        # `save` republishes `ledger.merged` verbatim, **the first save after
        # a restart wrote the stub back over the full record and the fields
        # were gone from the store for ever.** Consolidate has no other sink:
        # nothing else records how many prototypes a merge absorbed or refused,
        # so once they were overwritten there was nowhere left to ask. On the
        # live store all 48 of 48 records had lost them (task 113 Part A).
        #
        # `at` is deliberately still absent, and that is not the same bug: it
        # is `time.monotonic()`, the box's uptime, which means nothing across
        # a restart. A stamp that survives a reboot as a smaller number than
        # it was would be worse than no stamp.
        saved = state.get("merged") or {}
        for pid, into in retired.items():
            row = saved.get(pid)
            record: dict[str, Any] = {"pid": pid, "into": into,
                                      "restored_from_store": True}
            if isinstance(row, Mapping):
                for field, value in row.items():
                    if field not in ("pid", "into"):
                        record[field] = value
            ledger.merged.setdefault(pid, record)
        self.loads += 1
        # A restored bank is the state a save would produce, so the first save
        # after a load must not rewrite all of it: seed the write cache with
        # what the rows already say.
        self._seed_written(restored, now=now, wall_now=wall_now)
        record.update({
            "loaded": True,
            "persons": len(restored),
            "prototypes": sum(len(p.prototypes) for p in restored.values()),
            "rows": len(rows),
            "state_rows": state_rows,
            "persons_without_state": no_state,
            # Task 35 Part C.1: banks that exist in the table and were NOT
            # loaded because their pid had been merged into a labelled person.
            "retired_banks_skipped": skipped_retired,
            # Task 36 Part D.2: state entries carried from a retired pid onto
            # the pid its bank now lives under. `persons_without_state` above
            # is what this is measured against -- it was 1 at the 20:52 start
            # and re-armed Ryan's dwell wake (results 35 G.4).
            "state_carried_from_merged": carried,
            "retired_pids": sorted(retired),
            "wake_fired": sum(1 for p in restored.values() if p.wake_fired),
            "cutoff": cutoff,
            #: TASK 112 C.12: `expired` IS BOTH MECHANISMS. It was the in-memory
            #: refusals alone, and the TTL's real drop is the query's cutoff, so
            #: the field read 0 whether nothing had been dropped or everything
            #: had. The two halves are carried beside it so nobody has to guess
            #: which one moved; `expired_capped` appears when the count below the
            #: cutoff hit `EXPIRED_SCAN` and is therefore a floor, not a total.
            "expired": expired_in_memory + expired_by_cutoff,
            "expired_by_cutoff": expired_by_cutoff,
            "expired_in_memory": expired_in_memory,
            "why": "",
        })
        self.last_load = record
        log.info("perception.persons_store: loaded %s person(s), %s prototype(s), "
                 "%s already greeted; rows older than %s were not read",
                 record["persons"], record["prototypes"], record["wake_fired"], cutoff)
        return record

    def _person_from(self, pid: str, prototypes: list[Prototype],
                     fields: Mapping[str, Any] | None, row_last_seen: float | None,
                     *, now: float, wall_now: float) -> Person | None:
        """One restored `Person`, or None if it is past the TTL.

        A person with prototypes but no `state` entry is restored anyway -- the
        face is worth more than the visit -- with `wake_fired` FALSE, which is
        the conservative answer: we know who they are and we do not know that
        we greeted them, so they may be greeted. Losing the state row while
        keeping the bank means someone removed one of the two rows this class
        writes together.
        """
        def mono(value: Any, default: float | None = None) -> float | None:
            wall = parse_iso(value) if isinstance(value, str) else (
                float(value) if isinstance(value, (int, float)) else None)
            if wall is None:
                return default
            return now - (wall_now - wall)

        fields = fields or {}
        last_wall = parse_iso(fields.get("last_seen"))
        if last_wall is None:
            last_wall = row_last_seen
        if last_wall is None:
            return None
        if (wall_now - last_wall) > self.ttl_s:
            return None
        last_seen = now - (wall_now - last_wall)
        first_seen = mono(fields.get("first_seen"), last_seen) or last_seen
        person = Person(
            pid=pid,
            prototypes=prototypes[:K_PROTOTYPES],
            first_seen=first_seen,
            last_seen=last_seen,
            # `last_matched` defaults to -1e9 in `Person`, which is the "never"
            # this restores to when the row does not say: rules 5's 1.5 s
            # hysteresis window must not be handed a false recent match.
            last_matched=mono(fields.get("last_matched"), -1e9),
            visit_start=mono(fields.get("visit_start"), last_seen) or last_seen,
            observations=int(fields.get("observations") or 0),
            wake_fired=bool(fields.get("wake_fired")),
            wake_fired_at=mono(fields.get("wake_fired_at"), None),
            # TASK 210: the arrival latch rides the same row as the speaker's
            # and for the same reason this module's header gives for
            # `wake_fired` -- "or the same pid is greeted again". A latch that
            # did not survive the restart would wake the robot for a person
            # standing in front of it who had already been woken for, which
            # is `test_a_restart_with_a_person_present_mints_no_second_wake`
            # measured rather than argued. Absent from an older row it reads
            # False, which is the same conservative answer `wake_fired` takes.
            arrival_wake_fired=bool(fields.get("arrival_wake_fired")),
            arrival_wake_fired_at=mono(fields.get("arrival_wake_fired_at"), None),
            # Task 35 Part B.2: a restored bank is a bank that was EARNED --
            # only `bank_is_open` can put a prototype in `face_prototypes`, so
            # a row with slots passed the 20 s dwell and the attention gate at
            # some point before the restart. `banked_at` is the oldest
            # prototype's own stamp, which is when that happened; without it a
            # restored person would report `banked: false` while holding
            # twelve prototypes. `evidence` is deliberately NOT restored: it
            # is the visit's, and the visit did not survive the restart.
            banked_at=(min(p.ts for p in prototypes[:K_PROTOTYPES])
                       if prototypes else None),
        )
        return person

    # ---- save ------------------------------------------------------------

    def save(self, ledger: AnonLedger, now: float) -> dict[str, Any]:
        """Write the whole ledger. Called on the 60 s pass and at stop."""
        record: dict[str, Any] = {"saved": False, "why": self.why}
        if not self.available:
            self.last_save = record
            return record
        wall_now = self._wall()
        slots = 0
        skipped = 0
        persons = []
        for pid, person in sorted(ledger.persons.items()):
            key = person_entity_key(pid)
            # The pid on the person row, so a pid the tracker is holding can be
            # turned back into the row that carries the name (migration 0011).
            # `kind` is required on every `entities` write by the ACL's own
            # rule -- `acl.KeyRule.kinds` is checked against the value in the
            # write, never against the stored row. Once per process: see
            # `_pid_written`.
            if pid not in self._pid_written:
                self._set("entities", key, {"kind": "person", "face_person_id": pid})
                self._pid_written.add(pid)
            last_seen_wall = wall_now - (now - person.last_seen)
            first_seen_wall = wall_now - (now - person.first_seen)
            for index, proto in enumerate(person.prototypes[:K_PROTOTYPES]):
                blob = vector_bytes(proto.vector)
                if blob is None:
                    log.warning("perception.persons_store: %s slot %s is not %s "
                                "float32; not written", key, index, EMBEDDING_BYTES // 4)
                    continue
                ts_wall = wall_now - (now - proto.ts)
                row = {
                    # A WHOLE SLOT, ALWAYS. `Store.set` is INSERT .. ON CONFLICT
                    # and SQLite checks NOT NULL on the insert attempt, before
                    # the conflict resolves, so a partial update of an existing
                    # slot raises IntegrityError on `person_key` rather than
                    # touching one column (migration 0011's header; a test in
                    # tests/contract/test_store.py pins it).
                    "person_key": key,
                    "prototype_index": index,
                    "embedding": blob,
                    "bucket": bucket_text(proto.bucket),
                    "quality": proto.quality,
                    # first_seen is THIS CROP's: `absorb` replaces a slot
                    # wholesale, so the row's subject was first seen when it
                    # was banked, and that is also what restores `Prototype.ts`.
                    "first_seen": iso(ts_wall),
                    # last_seen is the PERSON's, identical across their twelve
                    # rows, because the rule it serves is "drop persons unseen
                    # 14 days" and the index on this column is the scan.
                    "last_seen": iso(last_seen_wall),
                }
                signature = (row["bucket"], row["quality"], row["first_seen"],
                             hashlib.blake2b(blob, digest_size=16).digest(),
                             int(last_seen_wall // LAST_SEEN_REFRESH_S))
                slot = slot_key(key, index)
                if self._written.get(slot) == signature:
                    skipped += 1
                    continue
                self._set("face_prototypes", slot, row)
                self._written[slot] = signature
                slots += 1
            persons.append({
                "pid": pid,
                "entity_key": key,
                "first_seen": iso(first_seen_wall),
                "last_seen": iso(last_seen_wall),
                "visit_start": iso(wall_now - (now - person.visit_start)),
                "last_matched": (None if person.last_matched <= -1e8
                                 else iso(wall_now - (now - person.last_matched))),
                "observations": int(person.observations),
                "wake_fired": bool(person.wake_fired),
                "arrival_wake_fired": bool(person.arrival_wake_fired),
                "arrival_wake_fired_at": person.arrival_wake_fired_at,
                "wake_fired_at": (None if person.wake_fired_at is None
                                  else iso(wall_now - (now - person.wake_fired_at))),
                "prototypes": len(person.prototypes),
            })
        payload = {
            "version": STATE_VERSION,
            "ts": iso(wall_now),
            "theta": ledger.theta,
            "persons": persons,
            # TASK 35 PART C.1: `retired pid -> {into, ...}`. Perception may
            # NOT write `entities.merged_into` -- it is deliberately absent
            # from `acl.PERCEPTION`'s column list so that perception, which
            # goes on writing the retired `anon:<pid>` row every time that
            # person is in frame before their face locks, cannot clear a
            # tombstone the enrolment side put there (`acl.py`, the ENROLMENT
            # docstring). So the retirement is published HERE, in the one
            # `state` row under the `perception.` prefix the ACL does allow,
            # and `load` above is what acts on it. The `entities.merged_into`
            # pointer for a human reader is an enrolment-kind write and is
            # made by task 35 Part C.2's one-time repair.
            "merged": {pid: {k: v for k, v in rec.items() if k != "at"}
                       for pid, rec in sorted(ledger.merged.items())},
            # The provisional clusters are deliberately NOT here: rules 5 drops
            # one after 10 s unseen, so a cluster that survived a restart would
            # be a mint decision made from evidence older than its own window.
            "note": "the anonymous ledger's per-person state; the vectors are in "
                    "face_prototypes and the pid is on the entities row",
        }
        self._set("state", PERSONS_STATE_KEY, {"json": payload})
        self.saves += 1
        self.slots_written += slots
        self.persons_saved = len(persons)
        record = {"saved": True, "persons": len(persons), "slots": slots,
                  "slots_unchanged": skipped, "merged": len(ledger.merged),
                  "at": payload["ts"], "why": ""}
        self.last_save = record
        return record

    def _seed_written(self, persons: Mapping[str, Person], *,
                      now: float, wall_now: float) -> None:
        for pid, person in persons.items():
            key = person_entity_key(pid)
            last_seen_wall = wall_now - (now - person.last_seen)
            for index, proto in enumerate(person.prototypes[:K_PROTOTYPES]):
                blob = vector_bytes(proto.vector)
                if blob is None:
                    continue
                self._written[slot_key(key, index)] = (
                    bucket_text(proto.bucket), proto.quality,
                    iso(wall_now - (now - proto.ts)),
                    hashlib.blake2b(blob, digest_size=16).digest(),
                    int(last_seen_wall // LAST_SEEN_REFRESH_S),
                )

    def _set(self, table: str, key: str, value: dict) -> None:
        """One write. A failure costs a counter and a log line, never a tick.

        `StoreSocketLedger.set` already swallows and counts its transport
        failures (Part A's rule: "a write must cost a row and never a tick");
        an in-process `Store.set` raises, and an ACL refusal over the socket
        raises too. Both end here.
        """
        try:
            self.store.set(table, key, value, writer=self.writer)
        except Exception as exc:  # noqa: BLE001 -- see the docstring
            self.failures += 1
            log.warning("perception.persons_store: %s[%s] write failed: %s",
                        table, key, exc)


__all__ = [
    "ANON_KEY_PREFIX", "EMBEDDING_BYTES", "LAST_SEEN_REFRESH_S",
    "PERSONS_STATE_KEY", "PROTOTYPE_LIMIT", "STATE_VERSION", "WRITER",
    "LedgerStore", "bucket_text", "iso", "parse_bucket", "parse_iso",
    "person_entity_key", "pid_from_entity_key", "slot_key", "vector_bytes",
    "vector_from_bytes",
]
