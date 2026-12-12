"""BRIEF 799 (decision 352, "recall that is in the reply, at once").

The memory legs -- topic pages, facts and marked moments -- kept WARM in this
process and searched with no Tier B call in front of them, so what they find
is in hand when his reply's first request is built (`turn.late_context`, the
`WARM` origin). On 12-04 the late_context memory legs were in 0 of 45 first
requests: they landed about 1.2 s after his commit behind a 528 ms Tier B
judge, while the request left at a median 246 ms (794 section 6, routes D-E).

WHAT IS WARM (`WarmMemory`), decoded once and held:

* the VECTOR MATRIX: one unit row per item that has a vector -- every live
  page's own vector (`mind.page_vector.<id>`, 548's), and the facts' and the
  newest moments' vectors, made here by the gateway's embedder at ambient
  priority (`keep`), since neither has a vector of its own in the store;
* the FACTS: every `fact.*` row (by key range, 795's `key_range`), in force
  checked at each search (`fact_in_force`, the robot's day);
* EVERY MARKED MOMENT (BRIEF 799b: 799 held the newest 1000, the kind of cap
  795 removed): every `mark_moment` row of the memory source (by event, on
  `ledger_source_event_id`, newest first). 4,276 on gx10-1 at 02:58Z 12-05,
  2.0 MB of JSON; read once at the boot and then only what is new.

KEPT ACROSS A RESTART (BRIEF 799b): the facts' and moments' vectors are kept
in `memory_vectors` (migration 0031), one row per item keyed by THE ROW
(`fact:<key>`, `moment:<id>`) with the sha256 of the words it was made of.
The boot load reads them whole and takes each whose hash still matches its
item's words; only what is new or changed is embedded, and the keeper writes
each new vector back (`persist`, a worker thread), replacing the row's old
one. Until that load and its embeds are done (`ready`) an item with no vector
is matched by its words; from then on only by its vector.

QUICK RECALL'S TURN MATRIX (`TurnMatrix`, BRIEF 799b (d)): every
`embeddings` row (22,207 on gx10-1, 02:58Z 12-05) held as one matrix by the
same keeper -- loaded once off the loop, refreshed after the last id held on
an `embeddings` append -- so recall's vector leg (`recall._vector_leg`) is a
matrix product on its worker thread instead of a vec0 k-nearest read.

REFRESHED ON WRITE: a `state` view hook (the key) and a ledger append hook
(the source) only MARK what changed -- a hook runs on whoever wrote, the loop
included (invariant 22), so it reads nothing -- and wake `keep`, which
re-reads exactly those keys and the moments after the last id held, on a
worker thread, then embeds what has no vector. Every search also applies the
marks first, on its own worker thread, so a fact told on the turn before is
found on this one.

THE SEARCH (`search`, a worker thread; numpy): the query's vector against the
matrix, every hit at or over quick recall's own floor (`recall.MIN_SCORE`,
0.35); before `ready`, an item with no vector yet is matched by its words,
the share of the query's content words it holds at the same floor. After it,
an item written since is embedded beside the query (`MemoryLegs`) when the
keeper has not reached it yet. At most `PAGE_LINES` pages,
`FACT_LINES` facts and `MOMENT_LINES` moments, best first.

THE QUERY (`MemoryLegs`): his words; a turn under `recall.MIN_QUERY_CHARS`
(24) is searched by the thread it continues -- the thread note's subject
(`social.thread_note.subject`, in memory) with his words -- since "Did you
remove it?" carries its subject in the thread. No subject, no search.

THE BOOT LOAD IS ONE READ PER KIND (BRIEF 799c). Live 12-05 the warm memory
was ready 7,063 ms (05:33Z) and 6,359 ms (05:48Z) after the keeper started,
with 4,901 kept vectors and nothing to embed. Seeded to the live counts it is
765 ms in a quiet process (the turn matrix's vec0 read 295 of it); the rest
was the GIL: sqlite3 lets go of it around every row it steps, and the old
load stepped about 37,000 rows (22,207 `embeddings`, 4,901 kept vectors,
4,276 moments, the state ranges) while the boot's other threads ran, each
row waiting its turn back -- beside one busy Python thread the kept vectors'
read took 30.1 s and the embeddings' 263 s. Now each boot read is ONE ROW:
an aggregate of JSON arrays and one blob of every vector (`group_concat` of
the 1,536-byte blobs, aligned with the arrays by the one scan that feeds
them), decoded as one array (34 ms and 303 ms beside the same busy thread).
A kept vector is taken by its row's STAMP: the item's row (`state.updated_at`
for a fact, the ledger row's `ts` for a moment) written before its vector
was kept (`memory_vectors.updated_at`) is the row it was made from, and is
not hashed; a row written at or after it is hashed and compared, so a row
changed while the brain was down is caught and re-embedded. `boot` runs the
load and the turn matrix's on a worker thread; the lifespan starts it before
the store's own warm and awaits it (at most `BOOT_WAIT_S`) before the socket
answers; `keep` finds it done.

REACH'S TURN WORDS (BRIEF 816): `reach.TurnWords`, the words of every turn
of `reach.context`'s 30-day window kept by turn id, is held here
(`turn_words`) and built once by the keeper on a worker thread right after
the boot load (`build_turn_words`, which hands it to reach with
`reach.hold_words`); each collect's window read then makes words only for the
turns it does not hold and lets go of those past the window's edge.

Nothing here reads the store on the event loop (490, 793, 798).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..store import holders as _holders

log = logging.getLogger("brain.context.warm_memory")

#: The consumer tag of the query's embed and of the items' embeds.
CONSUMER = "memory_legs"
CONSUMER_ITEMS = "memory_legs.warm"
#: The query's embed is on his turn's path: priority 0, quick recall's bound.
QUERY_DEADLINE_S = 0.4
#: The items' embeds are ambient (`docs/contracts/model-gateway.md`: "0
#: interactive, 1 ambient, 2 nightly"), in batches, deferring to a reply.
ITEM_PRIORITY = 2
EMBED_BATCH = 32
ITEM_EMBED_DEADLINE_S = 30.0
#: BRIEF 799b: the kept vectors' table (migration 0031) and its writer.
VECTORS_TABLE = "memory_vectors"
WRITER = "brain.context.warm_memory"
#: BRIEF 799b: after `ready`, at most this many items the keeper has not
#: embedded yet are embedded beside his query (priority 0, its deadline).
QUERY_ITEMS = 8
#: What one search returns, at most.
PAGE_LINES = 1
FACT_LINES = 2
MOMENT_LINES = 2
#: The vector width (bge-small, `embeddings` FLOAT[384]).
DIMENSIONS = 384
VECTOR_BYTES = DIMENSIONS * 4
#: BRIEF 799c: the lifespan waits at most this long for the boot load before
#: the socket answers; past it the keeper finishes the load.
BOOT_WAIT_S = 10.0

#: BRIEF 799c: the boot reads, each ONE ROW (module docstring). A vector blob
#: is every row's 1,536 bytes end to end, in the order of the arrays beside
#: it (one scan feeds every aggregate of the statement); a row of another
#: width is left out of both. SQLite's string bound (1e9 bytes by default)
#: holds about 650 k vectors.
_STATE_SQL = ('SELECT json_group_array(json_array("key", "updated_at", '
              'CASE WHEN json_valid("json") THEN json("json") ELSE json_quote("json") END)) '
              'FROM "state" WHERE "key" >= ? AND "key" < ?')
#: The moments: by event on `ledger_source_event_id` (the expression verbatim
#: from `store._EXPR_COLUMNS`), every one.
_MOMENTS_SQL = ('SELECT json_group_array(json_array("id", "ts", '
                'CASE WHEN json_valid("json") THEN json("json") ELSE json_quote("json") END)) '
                'FROM "ledger" WHERE "source" = ? AND json_extract(json, \'$.event\') = ?')
_KEPT_SQL = ('SELECT json_group_array("key"), json_group_array("text_hash"), '
             'json_group_array("updated_at"), CAST(group_concat("vector", \'\') AS BLOB) '
             f'FROM "{VECTORS_TABLE}" WHERE length("vector") = {VECTOR_BYTES}')
_TURNS_SQL = ('SELECT json_group_array(json_array("id", "source_table", "source_id", "text", '
              '"ts")), CAST(group_concat("embedding", \'\') AS BLOB) FROM "embeddings" '
              f'WHERE length("embedding") = {VECTOR_BYTES}')
#: BRIEF 942 (b1): the boot load takes the standing turns' vectors only: a
#: turn he talked past (`turns.superseded_by`, 687) is never in the matrix.
#: Still ONE statement (799c): the superseded ids ride as a third column.
_DEAD_TURNS_SQL = 'SELECT "id" FROM "turns" WHERE "superseded_by" IS NOT NULL'
_STANDING_TURNS_SQL = (
    _TURNS_SQL.replace(' FROM "embeddings" ',
                       ', (SELECT json_group_array("id") FROM "turns" '
                       'WHERE "superseded_by" IS NOT NULL) FROM "embeddings" ')
    + f' AND NOT ("source_table" = \'turns\' AND "source_id" IN ({_DEAD_TURNS_SQL}))')

PAGE, FACT, MOMENT = "page", "fact", "moment"
#: BRIEF 859 (3): HIS ASKS (`mind.asked`): "did you think about X?" gets the
#: item's state in the first request. One row, its items each a warm item.
ASKED = "asked"
#: BRIEF 943 (d): the asks' STANDING row (`mind.asked.STANDING_STATE`, held
#: equal by test): the asks still talked about, never the dropped and merged.
ASKED_STATE = "mind.standing.asked"
ASKED_LINES = 2
#: BRIEF 969 (e3): an ask's own floor, over quick recall's (`recall.MIN_SCORE`):
#: planning's value (decision 12-12). An ask the query line is ON by its
#: subject terms or candidates rides whatever its cosine (969 (1)).
ASKED_MIN_SCORE = 0.60
#: BRIEF 969 (e4): at most this many `{kind, key, score}` on a search's lines.
SCORES_MAX = 12
FACT_PREFIX = "fact."
PAGE_PREFIX = "mind.page."
VECTOR_PREFIX = "mind.page_vector."
MOMENT_EVENT = "mark_moment"
HOOK = "warm-memory"
#: BRIEF 854: the agenda's rows (`mind.residents.CURIOSITY_PREFIX`).
AGENDA_PREFIX = "curiosity."


class Lines(list):
    """BRIEF 969 (e4): a search's lines, and its hits' `{kind, key, score}`
    (`scores`, best first, at most `SCORES_MAX`) for the turn's recall row."""

    scores: list[dict[str, Any]]

    def __init__(self, lines: Any = ()) -> None:
        super().__init__(lines)
        self.scores = []


@dataclass
class WarmItem:
    """One warm thing: its line as the reply reads it, the words its vector
    is made of, and the vector once made (a unit row, or None)."""

    kind: str
    ident: str
    line: str
    words: str
    vector: Any = None
    payload: Any = None
    #: BRIEF 799b: the vector is in `memory_vectors` under this words' hash.
    saved: bool = False
    #: BRIEF 799c: the item's row as read: `state.updated_at` for a fact, the
    #: ledger row's `ts` for a moment ("" when the reader had none).
    stamp: str = ""
    #: BRIEF 866 (2): a page's TESTED view, "What I think: <brief>", or "".
    view: str = ""
    #: BRIEF 869 (867's rider): a page with no tested view that could hold
    #: one (not refused), as `blocks.pages_on_turn` marks it.
    no_view: bool = False


def text_hash(words: str) -> str:
    """BRIEF 799b: the hash a kept vector is held against (sha256, hex)."""
    return hashlib.sha256(str(words).encode("utf-8")).hexdigest()


def vector_key(key: tuple[str, str]) -> str:
    """BRIEF 799b: `memory_vectors.key`, the item's row: `fact:<state key>`,
    `moment:<ledger id>`."""
    return f"{key[0]}:{key[1]}"


def _blob(unit: Any) -> bytes:
    import numpy as np

    return np.asarray(unit, dtype="<f4").tobytes()


def _from_blob(raw: Any) -> Any:
    import numpy as np

    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) != DIMENSIONS * 4:
        return None
    return _unit(np.frombuffer(bytes(raw), dtype="<f4"))


def _unit(vector: Sequence[float] | None) -> Any:
    import numpy as np

    if vector is None:
        return None
    arr = np.asarray(vector, dtype=np.float32)
    if arr.shape != (DIMENSIONS,):
        return None
    norm = float(np.linalg.norm(arr))
    return arr / norm if norm else None


def _unit_rows(blob: Any) -> tuple[Any, Any]:
    """BRIEF 799c: one blob of 1,536-byte vectors as ONE unit-row float32
    array, and which rows are usable (a zero row is not)."""
    import numpy as np

    raw = bytes(blob or b"")
    n = len(raw) // VECTOR_BYTES
    rows = np.frombuffer(raw[:n * VECTOR_BYTES], dtype="<f4").reshape(n, DIMENSIONS)
    norms = np.linalg.norm(rows, axis=1)
    ok = np.isfinite(norms) & (norms > 0)
    out = np.zeros((n, DIMENSIONS), dtype=np.float32)
    out[ok] = rows[ok] / norms[ok, None]
    return out, ok


def _one_row(store: Any, sql: str, params: Sequence[Any] = ()) -> Sequence[Any] | None:
    """BRIEF 799c: the one row of an aggregate read, or None when the store
    has no raw read (a double) -- the caller then reads row by row."""
    read = getattr(store, "read_sql", None)
    if not callable(read):
        return None
    rows = read(sql, tuple(params))
    return tuple(rows[0]) if rows else ()


def _dead_turns(store: Any) -> set[int]:
    """BRIEF 942 (b1): the ids of the turns superseded (687's mark), on a
    store double with no raw read (the raw read takes them in its one row)."""
    try:
        return {int(r.get("id") or 0) for r in store.query(
            "turns", {"superseded_by": {">": 0}})}
    except Exception:  # noqa: BLE001 - a store with no turns table drops nothing
        log.debug("warm: the superseded turns were not read", exc_info=True)
        return set()


def _json_list(text: Any) -> list[Any]:
    got = json.loads(text) if isinstance(text, (str, bytes, bytearray)) else []
    return got if isinstance(got, list) else []


class _Kept:
    """BRIEF 799c: every kept vector from one read: `key -> row`, each row's
    `text_hash` and `updated_at`, and the vectors as one unit-row array."""

    def __init__(self, keys: Sequence[str] = (), hashes: Sequence[str] = (),
                 stamps: Sequence[str] = (), blob: Any = b"") -> None:
        self.vectors, self.ok = _unit_rows(blob)
        n = min(len(keys), len(hashes), len(stamps), len(self.ok))
        self.index = {str(keys[i]): i for i in range(n)}
        self.hashes = [str(h or "") for h in hashes[:n]]
        self.stamps = [str(t or "") for t in stamps[:n]]

    def __len__(self) -> int:
        return len(self.index)

    def take(self, key: str, stamp: str, words: str) -> Any:
        """The kept vector for `key` made from `words`, or None. Not hashed
        when the item's row was written before its vector was kept."""
        i = self.index.get(key)
        if i is None or not self.ok[i]:
            return None
        if not (stamp and stamp < self.stamps[i]) and self.hashes[i] != text_hash(words):
            return None
        return self.vectors[i]


def _terms(text: str) -> set[str]:
    from ..tools.memory import _terms as terms

    return terms(text)


def _page_item(pid: str, page: Mapping[str, Any], held: Mapping[str, Any] | None
               ) -> WarmItem | None:
    from mind import page_cards, page_links
    from mind import position as mind_position

    from .page_vectors import vector_text

    if not page_links.live(page):
        return None
    gist = page_cards.gist_of(page)
    summary = page_cards.summary_of(page)
    line = " · ".join(p for p in (gist, summary if summary and summary != gist else "") if p)
    if not line:
        return None
    view = mind_position.ride_line(page)
    #: BRIEF 877: the view names its page by id from here to `views_rode`.
    view = mind_position.ViewLine(view, pid) if view else ""
    item = WarmItem(PAGE, pid, line, vector_text(page) or line, view=view,
                    no_view=not view and not mind_position.refusal(page))
    item.vector = _unit((held or {}).get("vector"))
    return item


def _fact_item(key: str, payload: Mapping[str, Any], stamp: Any = "",
               today: Any = None) -> WarmItem | None:
    from ..tools.memory import fact_in_force, standing_mark

    text = str(payload.get("fact") or "").strip()
    if not text:
        return None
    #: BRIEF 940 (decision 393): a fact that no longer stands (retracted,
    #: superseded, past its `valid_until`) is no warm item, so its vector is
    #: never made, kept or in the matrix a turn's search multiplies; the
    #: search's own `fact_in_force` stays for one that lapses between reads.
    #: The row itself stays in `state` for the off-turn readers.
    if not fact_in_force(payload, today):
        return None
    who = str(payload.get("who") or "")
    when = str(payload.get("at") or "")[:10]
    line = " · ".join(p for p in (when, who, standing_mark(payload), text) if p)
    return WarmItem(FACT, key, line, f"{who} {text}".strip(), payload=dict(payload),
                    stamp=str(stamp or ""))


def _asked_items(payload: Any, stamp: Any = "") -> dict[tuple[str, str], WarmItem]:
    """BRIEF 859 (3): each ask of his as a warm item: its line is where it
    stands (`asked.state_line`), its words what he asked and the exchange."""
    from mind import asked as mind_asked

    out: dict[tuple[str, str], WarmItem] = {}
    if not isinstance(payload, Mapping):
        return out
    for item in payload.get(mind_asked.ITEMS) or ():
        if not isinstance(item, Mapping) or not item.get("id"):
            continue
        #: BRIEF 940 (decision 393): an ask dropped or merged away no longer
        #: stands (`asked.TALK_STATES`, the working block's own test): no
        #: warm item, no vector in the turn's search. The row keeps it.
        if item.get("state") not in mind_asked.TALK_STATES:
            continue
        words = mind_asked.warm_words(item)
        if not words:
            continue
        ident = str(item["id"])
        out[(ASKED, ident)] = WarmItem(ASKED, ident, mind_asked.state_line(item), words,
                                       payload=dict(item), stamp=str(stamp or ""))
    return out


def _moment_item(row: Mapping[str, Any]) -> WarmItem | None:
    payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
    text = str(payload.get("moment") or "").strip()
    if not text:
        return None
    when = str(payload.get("at") or "")[:16]
    return WarmItem(MOMENT, str(row.get("id")), " · ".join(p for p in (when, text) if p), text,
                    stamp=str(row.get("ts") or ""))


class TurnMatrix:
    """BRIEF 799b (d): quick recall's turn matrix -- every `embeddings` row
    as one unit-row float32 matrix, with each row's `source_table`,
    `source_id`, `text` and `ts` -- kept by `WarmMemory.keep`: `load` once
    and `refresh` (the rows after the last id held, on an `embeddings`
    append) on a worker thread. `nearest` is `recall._vector_leg`'s k-nearest
    (cosine, `1 - cos` as vec0's `distance`) once `ready`; until then the leg
    reads vec0 as before.

    BRIEF 942 (b1): ONLY STANDING TURNS. The boot load reads the vectors of
    turns not superseded (`_STANDING_TURNS_SQL`), and the merge's supersede
    mark tells the matrix (`drop`, from `RunEngine._mark_superseded`): the
    row is taken out (the last row moved into its place), and its id kept in
    `_dropped`, so a vector embedded after the mark is never taken in. A
    search multiplies standing rows only; the `embeddings` row and the turn
    stay for the off-turn readers."""

    #: The matrix grows by this share when full, so an append is not a copy.
    GROW = 1.5

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._vecs: Any = None
        self._n = 0
        self._meta: list[tuple[str, int, str, Any]] = []
        self._last = 0
        self._dirty = False
        #: BRIEF 942 (b1): turn id -> its row, and the superseded turn ids.
        self._pos: dict[int, int] = {}
        self._dropped: set[int] = set()
        self.ready = False
        self.counters: dict[str, int] = {"loads": 0, "refreshes": 0, "searches": 0,
                                         "dropped": 0}

    @property
    def size(self) -> int:
        return self._n

    def mark(self) -> None:
        """An `embeddings` row was appended (a hook, any thread): no read."""
        self._dirty = True

    @property
    def dirty(self) -> bool:
        return self._dirty or not self.ready

    def load(self, store: Any) -> int:
        """Every row (a worker thread): one vec0 read with no MATCH. BRIEF
        799c: ONE ROW -- the rows' ids and meta as one JSON array, their
        vectors as one blob -- into one array (row by row only on a store
        with no raw read)."""
        import numpy as np

        self._dirty = False
        got = _one_row(store, _STANDING_TURNS_SQL)
        if got is None:
            dead = _dead_turns(store)
            rows = store.query("embeddings")
            with self._lock:
                self._vecs, self._n, self._meta, self._last = None, 0, [], 0
                self._pos = {}
                self._dropped |= dead
                self._take(rows)
                self.ready = True
                self.counters["loads"] += 1
            return self._n
        metas = _json_list(got[0]) if got else []
        vecs, ok = _unit_rows(got[1] if got else b"")
        dead = {int(t) for t in _json_list(got[2] if len(got) > 2 else None)}
        n = min(len(metas), len(ok))
        ids = [int(metas[i][0] or 0) for i in range(n)]
        order = (range(n) if all(a < b for a, b in zip(ids, ids[1:], strict=False))
                 else sorted(range(n), key=ids.__getitem__))
        keep = [i for i in order if ok[i]]
        held = np.zeros((max(len(keep), int(len(keep) * self.GROW), 64), DIMENSIONS),
                        dtype=np.float32)
        held[:len(keep)] = vecs[keep]
        meta = [(str(metas[i][1] or ""), int(metas[i][2] or 0), str(metas[i][3] or ""),
                 metas[i][4]) for i in keep]
        with self._lock:
            self._vecs, self._n, self._meta = held, len(keep), meta
            self._pos = {m[1]: j for j, m in enumerate(meta) if m[0] == "turns"}
            self._dropped |= dead
            #: A drop told between the read and here is applied now.
            for tid in [t for t in self._dropped if t in self._pos]:
                self._remove(tid)
            self._last = max(ids, default=0)
            self.ready = True
            self.counters["loads"] += 1
        return self._n

    def refresh(self, store: Any) -> int:
        """The rows after the last id held (a worker thread)."""
        if not self.ready:
            return self.load(store)
        if not self._dirty:
            return 0
        self._dirty = False
        rows = store.query("embeddings", {"id": {">": int(self._last)}})
        with self._lock:
            took = self._take(rows)
            self.counters["refreshes"] += 1
        return took

    def _take(self, rows: Sequence[Mapping[str, Any]]) -> int:
        import numpy as np

        new = []
        for row in sorted(rows, key=lambda r: int(r.get("id") or 0)):
            rid = int(row.get("id") or 0)
            if rid <= self._last:
                continue
            unit = _from_blob(row.get("embedding"))
            self._last = rid
            if unit is None:
                continue
            if (str(row.get("source_table") or "") == "turns"
                    and int(row.get("source_id") or 0) in self._dropped):
                #: BRIEF 942 (b1): embedded after its turn was superseded.
                continue
            new.append((unit, (str(row.get("source_table") or ""),
                               int(row.get("source_id") or 0),
                               str(row.get("text") or ""), row.get("ts"))))
        if not new:
            return 0
        need = self._n + len(new)
        if self._vecs is None or need > len(self._vecs):
            grown = np.zeros((max(need, int(need * self.GROW), 64), DIMENSIONS),
                             dtype=np.float32)
            if self._vecs is not None and self._n:
                grown[:self._n] = self._vecs[:self._n]
            self._vecs = grown
        for i, (unit, meta) in enumerate(new):
            self._vecs[self._n + i] = unit
            self._meta.append(meta)
            if meta[0] == "turns":
                self._pos[meta[1]] = self._n + i
        self._n = need
        return len(new)

    def drop(self, turn_ids: Sequence[int]) -> int:
        """BRIEF 942 (b1): the turns `turn_ids` were superseded (the merge's
        mark, any thread): their rows leave the matrix at once and their ids
        are kept, so a later refresh or load never takes them back in.
        Returns the rows removed. No read."""
        removed = 0
        with self._lock:
            for tid in (int(t) for t in turn_ids):
                self._dropped.add(tid)
                if tid in self._pos:
                    self._remove(tid)
                    removed += 1
            self.counters["dropped"] += removed
        return removed

    def _remove(self, tid: int) -> None:
        """Under the lock: the last row moves into `tid`'s place."""
        at = self._pos.pop(tid)
        last = self._n - 1
        if at != last:
            self._vecs[at] = self._vecs[last]
            moved = self._meta[last]
            self._meta[at] = moved
            if moved[0] == "turns":
                self._pos[moved[1]] = at
        self._meta.pop()
        self._n = last

    def nearest(self, vector: Sequence[float], k: int) -> list[dict[str, Any]]:
        """The `k` rows nearest `vector` (a worker thread), as vec0's k-nearest
        read returns them: `source_table`, `source_id`, `text`, `ts`,
        `distance` (1 - cosine), nearest first."""
        import numpy as np

        query = _unit(vector)
        if query is None or k <= 0:
            return []
        with self._lock:
            n = self._n
            if not n:
                return []
            scores = self._vecs[:n] @ query
            k = min(int(k), n)
            top = np.argpartition(-scores, k - 1)[:k]
            top = top[np.argsort(-scores[top], kind="stable")]
            #: BRIEF 942 (b1): read under the lock, since `drop` moves rows.
            meta = [self._meta[i] for i in top]
            self.counters["searches"] += 1
        return [{"source_table": m[0], "source_id": m[1], "text": m[2],
                 "ts": m[3], "distance": 1.0 - float(scores[i])} for m, i in zip(meta, top,
                                                                                 strict=True)]

    def health(self) -> dict[str, Any]:
        return {"ready": self.ready, "rows": self._n, "last_id": self._last, **self.counters}


class WarmMemory:
    """The pages' vectors, the facts and every marked moment, in memory; the
    facts' and moments' vectors kept in `memory_vectors`."""

    def __init__(self, store: Any, *, moments_source: str = "memory",
                 today: Callable[[], Any] | None = None,
                 turns: TurnMatrix | None = None,
                 turn_words: Any = None,
                 agenda: Any = None) -> None:
        self.store = store
        #: BRIEF 854: the open agenda items' line vectors
        #: (`mind_loop.line_repeat.AgendaLines`), loaded and kept by this
        #: keeper beside the memory's own.
        self.agenda = agenda
        if agenda is not None:
            agenda.wake = self._notify
        #: BRIEF 816: reach's words per turn id (`mind.reach.TurnWords`),
        #: built by the keeper after the boot load (`build_turn_words`).
        self.turn_words = turn_words
        self.moments_source = str(moments_source or "memory")
        self._today = today
        #: BRIEF 799b (d): quick recall's turn matrix, kept by `keep` too.
        self.turns = turns
        self._lock = threading.Lock()
        self._items: dict[tuple[str, str], WarmItem] = {}
        self._loaded = False
        #: BRIEF 799b: the boot load, its kept vectors and its embeds are done;
        #: from then on the words answer nothing.
        self.ready = False
        self.ready_ms: int | None = None
        #: BRIEF 799c: the boot load (`boot`), once, whoever calls it first;
        #: `ready_ms` counts from its start.
        self._boot_lock = threading.Lock()
        self._booted = False
        self._started: float | None = None
        self.boot_ms: dict[str, int] = {}
        self._dirty: set[str] = set()
        self._moments_dirty = False
        self._last_moment = 0
        #: The matrix over the items with a vector, rebuilt when one changes.
        self._matrix: Any = None
        self._rows: list[WarmItem] = []
        self._stale_matrix = True
        #: `keep`'s wake, set from a hook on any thread.
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self.counters: dict[str, int] = {"loads": 0, "refreshes": 0, "searches": 0,
                                         "embedded": 0, "embed_failed": 0,
                                         "kept_loaded": 0, "persisted": 0,
                                         "persist_failed": 0, "by_words": 0}

    # -- refreshed on write: the hooks mark, they never read -----------------

    def attach(self) -> None:
        """The store's two hooks. Never raises."""
        try:
            self.store.register_view_hook(HOOK, self._on_state, tables=("state",))
            self.store.register_append_hook(HOOK, self._on_append)
        except Exception:  # noqa: BLE001 - unwarmed is the tool's own legs
            log.warning("warm memory: the store's hooks were not registered", exc_info=True)

    def _on_state(self, table: str, key: str | None) -> None:
        if (table == "state" and key and self.agenda is not None
                and key.startswith(AGENDA_PREFIX)):
            #: BRIEF 854: an item added, changed or closed; `mark` wakes us.
            self.agenda.mark()
            return
        if table != "state" or not key or not (key == ASKED_STATE or key.startswith(
                (FACT_PREFIX, PAGE_PREFIX, VECTOR_PREFIX))):
            return
        with self._lock:
            self._dirty.add(key)
        self._notify()

    def _on_append(self, table: str, source: Any) -> None:
        if table == "embeddings" and self.turns is not None:
            self.turns.mark()
            self._notify()
            return
        if table != "ledger" or source != self.moments_source:
            return
        with self._lock:
            self._moments_dirty = True
        self._notify()

    def _notify(self) -> None:
        loop, wake = self._loop, self._wake
        if loop is None or wake is None or loop.is_closed():
            return
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(wake.set)

    # -- the reads: a worker thread only --------------------------------------

    def _day(self) -> Any:
        """The robot's day as `search` reads it (None: the tool's own)."""
        return self._today() if self._today is not None else None

    def _kept(self) -> _Kept:
        """BRIEF 799c: every kept vector in ONE read (one row: the keys,
        hashes and stamps as JSON arrays, the vectors as one blob) and one
        array. Row by row only on a store with no raw read."""
        try:
            got = _one_row(self.store, _KEPT_SQL)
            if got is None:
                rows = [r for r in self.store.query(VECTORS_TABLE)
                        if isinstance(r.get("vector"), (bytes, bytearray, memoryview))
                        and len(r["vector"]) == VECTOR_BYTES]
                return _Kept([str(r.get("key") or "") for r in rows],
                             [r.get("text_hash") for r in rows],
                             [r.get("updated_at") for r in rows],
                             b"".join(bytes(r["vector"]) for r in rows))
            if not got:
                return _Kept()
            return _Kept(_json_list(got[0]), _json_list(got[1]), _json_list(got[2]), got[3])
        except Exception:  # noqa: BLE001 - a store without 0031 embeds them all
            log.warning("warm memory: the kept vectors were not read", exc_info=True)
            return _Kept()

    def _state_rows(self, prefix: str) -> list[tuple[str, str, Any]]:
        """`(key, updated_at, json)` of the `state` rows under `prefix`, by
        key range (795), in one row (799c)."""
        from ..tools.memory import key_range

        got = _one_row(self.store, _STATE_SQL, (key_range(prefix)["key"][">="],
                                                key_range(prefix)["key"]["<"]))
        if got is None:
            return [(str(r.get("key") or ""), str(r.get("updated_at") or ""), r.get("json"))
                    for r in self.store.query("state", key_range(prefix))]
        return [(str(r[0] or ""), str(r[1] or ""), r[2])
                for r in (_json_list(got[0]) if got else []) if isinstance(r, list)
                and len(r) == 3]

    def _moment_rows(self) -> list[dict[str, Any]]:
        """Every marked moment (799b (a): no cap) as `{id, ts, json}`, by
        event on its index, in one row (799c)."""
        where = {"source": self.moments_source, "event": MOMENT_EVENT}
        got = _one_row(self.store, _MOMENTS_SQL, (self.moments_source, MOMENT_EVENT))
        if got is None:
            return list(self.store.query("ledger", where, order="id desc"))
        return [{"id": r[0], "ts": r[1], "json": r[2]}
                for r in (_json_list(got[0]) if got else []) if isinstance(r, list)
                and len(r) == 3]

    def load(self) -> int:
        """Everything, read once (a worker thread). The number of items.
        BRIEF 799c: five reads, each one row; no item's text hashed unless
        its row was written at or after its kept vector."""
        from mind import pages as mind_pages

        items: dict[tuple[str, str], WarmItem] = {}
        vectors = {key[len(VECTOR_PREFIX):]: payload
                   for key, _stamp, payload in self._state_rows(VECTOR_PREFIX)}
        for key, _stamp, payload in self._state_rows(PAGE_PREFIX):
            if not key.startswith(PAGE_PREFIX) or not isinstance(payload, Mapping):
                continue
            pid = key[len(PAGE_PREFIX):]
            page = mind_pages.empty_page(pid)
            page.update(payload)
            held = vectors.get(pid)
            item = _page_item(pid, page, held if isinstance(held, Mapping) else None)
            if item is not None:
                items[(PAGE, pid)] = item
        for key, stamp, payload in self._state_rows(FACT_PREFIX):
            if isinstance(payload, Mapping):
                item = _fact_item(key, payload, stamp, self._day())
                if item is not None:
                    items[(FACT, item.ident)] = item
        try:
            #: BRIEF 859: one row, read as every boot read is (799c: one
            #: statement, by key range on the index).
            for key, stamp, payload in self._state_rows(ASKED_STATE):
                if key == ASKED_STATE:
                    items.update(_asked_items(payload, stamp))
        except Exception:  # noqa: BLE001 - no asks warm is the old memory
            log.warning("warm memory: his asks were not read", exc_info=True)
        last = 0
        for row in self._moment_rows():
            last = max(last, int(row.get("id") or 0))
            item = _moment_item(row)
            if item is not None:
                items[(MOMENT, item.ident)] = item
        #: BRIEF 799b (b), 799c: a kept vector made from its item's words now.
        kept = self._kept()
        taken = 0
        for k, item in items.items():
            if item.kind == PAGE:
                continue
            unit = kept.take(vector_key(k), item.stamp, item.words)
            if unit is not None:
                item.vector, item.saved = unit, True
                taken += 1
        with self._lock:
            #: A vector already made for the same words is kept.
            for k, item in items.items():
                old = self._items.get(k)
                if old is not None and item.vector is None and old.words == item.words:
                    item.vector, item.saved = old.vector, old.saved
            self._items = items
            self._last_moment = max(self._last_moment, last)
            self._moments_dirty = False
            self._dirty.clear()
            self._loaded = True
            self._stale_matrix = True
            self.counters["loads"] += 1
            self.counters["kept_loaded"] += taken
        return len(items)

    def boot(self) -> bool:
        """BRIEF 799c: the boot load (a worker thread, never the loop): the
        items and their kept vectors (`load`), then the turn matrix; ready at
        once when nothing is left to embed. Once: a second caller waits for
        the first and returns. True when ready."""
        with self._boot_lock:
            if self._booted:
                return self.ready
            if self._started is None:
                self._started = time.monotonic()
            began = time.monotonic()
            try:
                self.load()
            except Exception:  # noqa: BLE001 - the keeper's refresh loads it then
                log.warning("warm memory: the boot load failed", exc_info=True)
            #: BRIEF 854: the open items' line vectors, kept ones taken.
            if self.agenda is not None:
                try:
                    self.agenda.load()
                except Exception:  # noqa: BLE001 - the keeper loads it then
                    log.warning("warm memory: the agenda's lines were not loaded",
                                exc_info=True)
            loaded = time.monotonic()
            turns = self.turns
            if turns is not None and turns.dirty:
                try:
                    turns.load(self.store)
                except Exception:  # noqa: BLE001 - recall reads vec0 meanwhile
                    log.warning("warm memory: the turn matrix was not loaded", exc_info=True)
            self.boot_ms = {"load": int((loaded - began) * 1000),
                            "turns": int((time.monotonic() - loaded) * 1000)}
            self._booted = True
            if self._loaded and not self.unembedded(1):
                self._set_ready()
            return self.ready

    def _set_ready(self) -> None:
        if self.ready:
            return
        self.ready = True
        self.ready_ms = int((time.monotonic() - (self._started or time.monotonic())) * 1000)
        log.info("warm memory: ready in %d ms (%d kept vectors loaded, %d embedded; "
                 "the load %s ms, the turn matrix %s ms)", self.ready_ms,
                 self.counters["kept_loaded"], self.counters["embedded"],
                 self.boot_ms.get("load", "?"), self.boot_ms.get("turns", "?"))

    def refresh(self) -> int:
        """What the hooks marked, re-read (a worker thread). The number of
        keys and moments taken."""
        if not self._loaded:
            return self.load()
        with self._lock:
            keys, self._dirty = self._dirty, set()
            moments, self._moments_dirty = self._moments_dirty, False
            after = self._last_moment
        if not keys and not moments:
            return 0
        from mind import pages as mind_pages

        changed: dict[tuple[str, str], WarmItem | None] = {}
        pids = set()
        for key in keys:
            if self._stop_begun("the marked keys"):
                return 0
            if key == ASKED_STATE:
                #: BRIEF 859: the whole row again; an ask gone from it goes.
                row = self.store.get("state", key)
                fresh = _asked_items((row or {}).get("json"), (row or {}).get("updated_at"))
                with self._lock:
                    held = [k for k in self._items if k[0] == ASKED]
                for k in held:
                    changed.setdefault(k, None)
                changed.update(fresh)
            elif key.startswith(FACT_PREFIX):
                row = self.store.get("state", key)
                payload = (row or {}).get("json")
                changed[(FACT, key)] = (_fact_item(key, payload, (row or {}).get("updated_at"),
                                                   self._day())
                                        if isinstance(payload, Mapping) else None)
            elif key.startswith(VECTOR_PREFIX):
                pids.add(key[len(VECTOR_PREFIX):])
            elif key.startswith(PAGE_PREFIX):
                pids.add(key[len(PAGE_PREFIX):])
        for pid in pids:
            if self._stop_begun("the pages"):
                return 0
            row = self.store.get("state", PAGE_PREFIX + pid)
            payload = (row or {}).get("json")
            held = (self.store.get("state", VECTOR_PREFIX + pid) or {}).get("json")
            if isinstance(payload, Mapping):
                page = mind_pages.empty_page(pid)
                page.update(payload)
                changed[(PAGE, pid)] = _page_item(
                    pid, page, held if isinstance(held, Mapping) else None)
            else:
                changed[(PAGE, pid)] = None
        last = after
        if moments and self._stop_begun("the moments"):
            return 0
        if moments:
            #: BRIEF 799b (a): every moment after the last id held, no cap.
            for row in self.store.query("ledger", {"source": self.moments_source,
                                                   "event": MOMENT_EVENT,
                                                   "id": {">": int(after)}},
                                        order="id desc"):
                last = max(last, int(row.get("id") or 0))
                changed[(MOMENT, str(row.get("id")))] = _moment_item(row)
        with self._lock:
            for k, item in changed.items():
                old = self._items.get(k)
                if item is None:
                    self._items.pop(k, None)
                    continue
                if (old is not None and item.vector is None and item.kind != PAGE
                        and old.words == item.words):
                    item.vector, item.saved = old.vector, old.saved
                self._items[k] = item
            self._last_moment = max(self._last_moment, last)
            self._stale_matrix = True
            self.counters["refreshes"] += 1
        return len(changed)

    # -- the items' vectors ----------------------------------------------------

    @staticmethod
    def _stop_begun(step: str) -> bool:
        """BRIEF 939 (rider): has `stop.warm_memory` begun? Read by `refresh`
        between its steps (each key, each page, the moments' query), so a
        refresh running at the stop ends at the next step and the stop's
        wait is one store read, not the whole re-read (live 12-11 00:26:57Z:
        "stop abandoned ... WarmMemory.refresh, 3.0s"). The holder is the
        job's (`asyncio.to_thread` copies the context); nobody's work: False.
        What was marked and not taken is not re-marked: the store closes."""
        if not _holders.stopping():
            return False
        log.info("warm memory: the stop began; the refresh ends before %s", step)
        return True

    def unembedded(self, limit: int = EMBED_BATCH) -> list[tuple[tuple[str, str], str]]:
        """Facts and moments with no vector yet, newest moments first. Pure
        memory (no read)."""
        with self._lock:
            out = [(k, it.words) for k, it in self._items.items()
                   if it.vector is None and it.kind != PAGE and it.words]
        out.sort(key=lambda x: (x[0][0] != FACT, -int(x[0][1]) if x[0][1].isdigit() else 0))
        return out[:limit]

    def pending(self, limit: int = QUERY_ITEMS) -> list[tuple[tuple[str, str], str]]:
        """BRIEF 799b: the marks applied (a worker thread), then what is still
        unembedded, at most `limit`."""
        self.refresh()
        return self.unembedded(limit)

    def put_vectors(self, keys: Sequence[tuple[str, str]], words: Sequence[str],
                    vectors: Sequence[Sequence[float]]) -> int:
        put = 0
        with self._lock:
            for k, text, vector in zip(keys, words, vectors, strict=False):
                item = self._items.get(k)
                unit = _unit(vector)
                if item is None or unit is None or item.words != text:
                    continue
                item.vector = unit
                item.saved = False
                put += 1
            if put:
                self._stale_matrix = True
                self.counters["embedded"] += put
        return put

    def persist(self) -> int:
        """BRIEF 799b: every vector not yet kept, written to `memory_vectors`
        under its row's key with its words' hash, replacing the row's old one
        (a worker thread: the keeper's). The number written."""
        with self._lock:
            todo = [(k, it, it.words, it.vector) for k, it in self._items.items()
                    if it.kind != PAGE and it.vector is not None and not it.saved]
        put = 0
        for k, item, words, unit in todo:
            try:
                if k[0] == FACT and item.stamp and not self._row_unchanged(k[1], item.stamp):
                    #: BRIEF 799c: the row changed since it was read; kept
                    #: after it, this vector would be taken by the next boot
                    #: unhashed. The refresh brings the new words.
                    continue
                self.store.set(VECTORS_TABLE, vector_key(k),
                               {"text_hash": text_hash(words), "vector": _blob(unit)},
                               writer=WRITER)
            except Exception:  # noqa: BLE001 - kept at the next pass
                self.counters["persist_failed"] += 1
                log.warning("warm memory: a vector was not kept", exc_info=True)
                break
            with self._lock:
                if item.words == words and item.vector is unit:
                    item.saved = True
            put += 1
        self.counters["persisted"] += put
        return put

    def _row_unchanged(self, key: str, stamp: str) -> bool:
        row = self.store.get("state", key)
        return str((row or {}).get("updated_at") or "") == stamp

    async def keep(self, gateway: Any) -> None:
        """The keeper, on the loop: the load, the turn matrix, every refresh
        and every write of a kept vector on a worker thread, the items'
        embeds through the gateway (deferring to a reply). Runs until
        cancelled; never raises otherwise."""
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        if self._started is None:
            self._started = time.monotonic()
        try:
            #: BRIEF 799c: the lifespan's boot load, done already (or this
            #: waits for it on a worker thread); then what was written while
            #: it ran, which woke nobody.
            await asyncio.to_thread(self.boot)
            await asyncio.to_thread(self.refresh)
        except Exception:  # noqa: BLE001 - a search loads it then
            log.warning("warm memory: the first load failed", exc_info=True)
        await self._keep_turns()
        #: BRIEF 816: after the socket answers, so it never holds the boot.
        await asyncio.to_thread(self.build_turn_words)
        while True:
            try:
                await self._embed_missing(gateway)
                await asyncio.to_thread(self.persist)
                if not self.ready and self._loaded and not self.unembedded(1):
                    self._set_ready()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - the words answer meanwhile
                self.counters["embed_failed"] += 1
                log.info("warm memory: the items were not embedded", exc_info=True)
            if self.agenda is not None:
                try:
                    #: BRIEF 854: the agenda's lines, here and never in a call.
                    await self.agenda.keep(gateway)
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001 - the next wake tries again
                    log.info("warm memory: the agenda's lines were not kept", exc_info=True)
            await self._wake.wait()
            self._wake.clear()
            try:
                await asyncio.to_thread(self.refresh)
            except Exception:  # noqa: BLE001 - the next write tries again
                log.warning("warm memory: the refresh failed", exc_info=True)
            await self._keep_turns()

    def build_turn_words(self, now: float | None = None) -> int:
        """BRIEF 816: reach's words per turn id, built once (a worker thread)
        and handed to `reach.context` for this store. The number of turns
        held; 0 with no keep. Never raises."""
        keep = self.turn_words
        if keep is None or getattr(keep, "built", False):
            return len(keep) if keep is not None else 0
        try:
            held = int(keep.build(now=now))
        except Exception:  # noqa: BLE001 - the first collect builds it then
            log.warning("warm memory: reach's turn words were not built", exc_info=True)
            return 0
        log.info("warm memory: reach's turn words built, %d turns in %s ms",
                 held, keep.build_ms)
        return held

    async def _keep_turns(self) -> None:
        turns = self.turns
        if turns is None or not turns.dirty:
            return
        try:
            await asyncio.to_thread(turns.refresh, self.store)
        except Exception:  # noqa: BLE001 - recall reads vec0 meanwhile
            log.warning("warm memory: the turn matrix was not refreshed", exc_info=True)

    async def _embed_missing(self, gateway: Any) -> None:
        if gateway is None or not callable(getattr(gateway, "embed", None)):
            return
        from ..scheduler.hold import embed_deferrable

        while True:
            batch = self.unembedded(EMBED_BATCH)
            if not batch:
                return
            keys = [k for k, _ in batch]
            words = [w for _, w in batch]
            made = await embed_deferrable(gateway, words, f"embed:{CONSUMER_ITEMS}",
                                          deadline_s=ITEM_EMBED_DEADLINE_S,
                                          priority=ITEM_PRIORITY,
                                          tags={"consumer": CONSUMER_ITEMS})
            if not self.put_vectors(keys, words, list(made)):
                return
            #: Kept as it goes: a restart mid-way re-embeds only the rest.
            await asyncio.to_thread(self.persist)

    # -- the search: a worker thread -------------------------------------------

    def _matrix_now(self) -> tuple[Any, list[WarmItem]]:
        import numpy as np

        if self._stale_matrix:
            rows = [it for it in self._items.values() if it.vector is not None]
            self._rows = rows
            self._matrix = (np.vstack([it.vector for it in rows]) if rows
                            else np.zeros((0, DIMENSIONS), dtype=np.float32))
            self._stale_matrix = False
        return self._matrix, self._rows

    def search(self, text: str, vector: Sequence[float] | None = None) -> list[str]:
        """The lines for `text` (a worker thread): `scored_search`'s lines."""
        return self.scored_search(text, vector)

    def scored_search(self, text: str, vector: Sequence[float] | None = None) -> Lines:
        """The lines for `text` (a worker thread): pages, facts, moments and
        asks, each at or over its floor (quick recall's, `recall.MIN_SCORE`;
        an ask's own, `ASKED_MIN_SCORE`), bounded per kind, ALL KINDS IN ONE
        ORDER BY SCORE (BRIEF 969 (e2): an ask no longer leads whatever its
        score). The words answer only until `ready` (BRIEF 799b). BRIEF 969
        (e4): each hit taken as `{kind, key, score}` on the result's
        `scores`, best first."""
        from mind import asked as mind_asked

        from ..tools.memory import fact_in_force
        from .recall import MIN_SCORE

        self.refresh()
        query = _unit(vector)
        want = _terms(text) if not self.ready else set()
        today = self._today() if self._today is not None else None
        scored: list[tuple[float, WarmItem]] = []
        with self._lock:
            asks = [it for it in self._items.values() if it.kind == ASKED]
        #: BRIEF 969 (1) (planning, decision 12-12): an ask is returned when
        #: the query line is ON it by its subject terms or candidates
        #: (`mind.asked.on_subject`), or its cosine is at or over
        #: `ASKED_MIN_SCORE`: no floor alone can tell its subject.
        on = {id(it) for it in asks if mind_asked.on_subject(it.payload or {}, text)}
        with self._lock:
            self.counters["searches"] += 1
            if query is not None:
                matrix, rows = self._matrix_now()
                if len(rows):
                    sims = matrix @ query
                    for i in (sims >= MIN_SCORE).nonzero()[0]:
                        scored.append((float(sims[i]), rows[i]))
                    if on:
                        scored += [(float(sims[i]), row) for i, row in enumerate(rows)
                                   if id(row) in on and sims[i] < MIN_SCORE]
            if want:
                for item in self._items.values():
                    if item.vector is not None and query is not None:
                        continue
                    share = len(want & _terms(item.words)) / len(want)
                    if share >= MIN_SCORE or id(item) in on:
                        scored.append((share, item))
                        self.counters["by_words"] += 1
        held = {id(it) for _s, it in scored}
        scored += [(0.0, it) for it in asks if id(it) in on and id(it) not in held]
        scored.sort(key=lambda x: x[0], reverse=True)
        bound = {PAGE: PAGE_LINES, FACT: FACT_LINES, MOMENT: MOMENT_LINES,
                 ASKED: ASKED_LINES}
        taken: dict[str, list[str]] = {PAGE: [], FACT: [], MOMENT: [], ASKED: []}
        ordered: list[tuple[str, str]] = []
        scores: list[dict[str, Any]] = []
        views: dict[str, str] = {}
        no_view: set[str] = set()
        for score, item in scored:
            if len(taken[item.kind]) >= bound[item.kind] or item.line in taken[item.kind]:
                continue
            if item.kind == ASKED and score < ASKED_MIN_SCORE and id(item) not in on:
                continue
            if item.kind == FACT and not fact_in_force(item.payload or {}, today):
                continue
            taken[item.kind].append(item.line)
            ordered.append((item.kind, item.line))
            hit = {"kind": item.kind, "key": item.ident, "score": round(score, 4)}
            if id(item) in on:
                hit["on"] = True
            scores.append(hit)
            if item.kind == PAGE and item.view:
                views[item.line] = item.view
            elif item.kind == PAGE and item.no_view:
                no_view.add(item.line)
        #: BRIEF 866 (2): each page's TESTED view right under its own card.
        #: BRIEF 869 (867's rider): a card with none carries the no-view
        #: instruction there instead, for `late_context._memory_text` to place.
        from mind import position as mind_position

        out = Lines(x for kind, line in ordered
                    for x in ((line, views.get(line, "") or (
                        mind_position.NO_VIEW_INSTRUCTION if line in no_view else ""))
                        if kind == PAGE else (line,)) if x)
        out.scores = scores[:SCORES_MAX]
        return out

    def health(self) -> dict[str, Any]:
        with self._lock:
            kinds = {k: sum(1 for x in self._items if x[0] == k) for k in (PAGE, FACT, MOMENT)}
            vectors = sum(1 for it in self._items.values() if it.vector is not None)
        out = {"loaded": self._loaded, "ready": self.ready, "ready_ms": self.ready_ms,
               "boot_ms": dict(self.boot_ms), **kinds, "vectors": vectors, **self.counters}
        if self.turns is not None:
            out["turns"] = self.turns.health()
        if self.turn_words is not None:
            out["turn_words"] = self.turn_words.health()
        if self.agenda is not None:
            out["agenda_lines"] = self.agenda.health()
        return out


def short(text: str) -> bool:
    """Under quick recall's trigger (`recall.MIN_QUERY_CHARS`)."""
    from .recall import MIN_QUERY_CHARS

    return len(" ".join(str(text or "").split())) < MIN_QUERY_CHARS


class MemoryLegs:
    """`LateContext.memory_legs`: `await legs(session_id, his words)` -> the
    warm lines. The query's embed on the gateway's worker thread, the search
    on another; the thread note's subject from memory. Never raises."""

    def __init__(self, warm: WarmMemory, gateway: Any, *, store: Any = None) -> None:
        self.warm = warm
        self.gateway = gateway
        self.store = store if store is not None else warm.store

    async def query_for(self, session_id: str, text: str) -> str:
        words = " ".join(str(text or "").split())
        if not words or not short(words):
            return words
        from ..social import thread_note

        known, on = thread_note.subject(session_id)
        if not known and self.store is not None:
            note = await asyncio.to_thread(thread_note.read, self.store)
            if note and str(note.get("session_id") or "") == str(session_id or ""):
                on = " ".join(str(note.get("on") or "").split())
        return f"{on} {words}" if on else ""

    async def __call__(self, session_id: str, text: str) -> list[str]:
        try:
            query = await self.query_for(session_id, text)
            if not query:
                return []
            vector = None
            embed = getattr(self.gateway, "embed", None)
            if callable(embed):
                #: BRIEF 799b: once ready, what was written since and is not
                #: embedded yet goes beside the query (the keeper keeps it).
                missing = (await asyncio.to_thread(self.warm.pending, QUERY_ITEMS)
                           if self.warm.ready else [])
                calls = [embed([query], query=True, priority=0, deadline_s=QUERY_DEADLINE_S,
                               tags={"consumer": CONSUMER})]
                if missing:
                    calls.append(embed([w for _, w in missing], priority=0,
                                       deadline_s=QUERY_DEADLINE_S,
                                       tags={"consumer": CONSUMER_ITEMS}))
                try:
                    got = await asyncio.wait_for(
                        asyncio.gather(*calls, return_exceptions=True), QUERY_DEADLINE_S)
                    if isinstance(got[0], BaseException):
                        raise got[0]
                    vector = got[0][0] if got[0] else None
                    if missing and not isinstance(got[1], BaseException):
                        if self.warm.put_vectors([k for k, _ in missing],
                                                 [w for _, w in missing], list(got[1])):
                            self.warm._notify()
                except TimeoutError:
                    log.info("memory legs: the query's embed passed %.1f s",
                             QUERY_DEADLINE_S)
                except Exception:  # noqa: BLE001 - no vector, no vector search
                    log.debug("memory legs: no vector for the query", exc_info=True)
            return await asyncio.to_thread(self.warm.scored_search, query, vector)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a leg never costs his turn
            log.warning("memory legs: the search failed", exc_info=True)
            return []


__all__ = ["BOOT_WAIT_S", "CONSUMER", "FACT", "MOMENT", "MemoryLegs", "PAGE", "TurnMatrix",
           "VECTORS_TABLE", "WarmMemory", "short", "text_hash", "vector_key"]
