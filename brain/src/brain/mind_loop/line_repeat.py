"""BRIEF 697c (1): a line to him is embedded at its minting and compared with
every open item's line, so a repeat in other words reinforces the item it
repeats.

`mind.curiosity.repeat_of` holds the rule and the bar; this is the embedding
half, which needs the gateway and so lives brain-side, as 707's
`want_taste` does. THE EMBEDDER IS 707's: bge-small-en-v1.5 in process
(`Gateway.embed`, 384 floats, CPU, one `ledger` row of tier `embed`).

**BRIEF 854: THE OPEN LINES ARE HELD WARM (799's pattern).** Until 854 every
call embedded the new line AND every open item's line (833 to 1,053 per
call, live), the per-process cache filling only on success; every call since
11-30 (750 of 750) died on its 10 s deadline, so no repeat was ever judged
and the line minted as before. Now:

* `AgendaLines` holds each open item's line vector, by the item's ROW
  (`agenda:<curiosity key>`) with the sha256 of its words, kept in
  `memory_vectors` (migration 0031) so a restart loads them and embeds none;
* it is loaded at boot on the warm memory's keeper worker (`WarmMemory.boot`,
  beside its own load), EXTENDED when an item is added and its vector DROPPED
  (memory and row) when it closes -- the keeper re-reads the open rows on a
  `curiosity.*` write (the state hook) and after every call (a write by
  another process wakes no hook), embeds what is new at ambient priority,
  and writes it back;
* a call (`line_vectors`) embeds ONLY its own new line(s), and the
  comparison is ONE matrix product of them against the held matrix
  (`HeldVectors.cosine`). A first build after a cold start is the keeper's,
  never inside a caller's deadline: until a line is held it is not compared.

**BRIEF 854b: A REPEAT IS THE SAME QUESTION.** A line with a producer's
head ("About <topic>: ", "To ask him about <topic>: ", `page_cards.question_for`)
also holds its question without the head (`<key>#question`, same table, same
keeper), and a call embeds a new prefixed line's question beside it;
`curiosity.repeat_of` needs both cosines at the bar.

Where it runs: loom, reverie and preoccupation (`reflective._pass_once`,
between the reply and `apply`, onto the pass's `lines`), and the inner
life's WONDER lines (`inner_life`, before `apply_effects`). No vector (no
gateway, a failure, a deadline) is no repeat judged: the line mints as
before. Never raises.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import Any

from mind import curiosity, residents

log = logging.getLogger(__name__)

EMBED_DEADLINE_S = 10.0
EMBED_PRIORITY = 1
CONSUMER = "agenda.line_repeat"
#: BRIEF 854: the held lines' own embeds, ambient, in batches (799's).
CONSUMER_HELD = "agenda.line_repeat.held"
HELD_PRIORITY = 2
HELD_BATCH = 32
HELD_DEADLINE_S = 30.0
#: BRIEF 854: the kept vectors' rows in `memory_vectors`: `agenda:<curiosity key>`.
KEY_PREFIX = "agenda:"
WRITER = "brain.mind_loop.line_repeat"
#: BRIEF 854b: a prefixed line's second vector, its question without the head.
QUESTION_SUFFIX = "#question"
#: The vectors a call made for its own lines, kept so the keeper takes the
#: minted item's vector without an embed; at most this many, newest kept.
FRESH_MAX = 64


def vector_key(key: str) -> str:
    return f"{KEY_PREFIX}{key}"


def _kept_sql() -> tuple[str, tuple[str, str]]:
    from ..context.warm_memory import VECTOR_BYTES, VECTORS_TABLE

    return (f'SELECT json_group_array("key"), json_group_array("text_hash"), '
            f'CAST(group_concat("vector", \'\') AS BLOB) FROM "{VECTORS_TABLE}" '
            f'WHERE "key" >= ? AND "key" < ? AND length("vector") = {VECTOR_BYTES}',
            (KEY_PREFIX, KEY_PREFIX[:-1] + ";"))


def _held_rows(store: Any) -> dict[str, str]:
    """`{curiosity key: its line}` for every open row `repeat_of` may compare
    (a glance and a merged row never are). One read (808's). BRIEF 854b: a
    line with a producer's head also holds its question without it, under
    `<key>#question` (`curiosity.question_of`)."""
    from mind.topics import MERGED_INTO_FIELD

    out: dict[str, str] = {}
    for key, row in curiosity.open_rows(store, cache={}):
        if residents.is_glance(key, row) or row.get(MERGED_INTO_FIELD):
            continue
        text = str(row.get("question") or "")
        if text.strip():
            out[str(key)] = text
            asked = curiosity.question_of(text)
            if asked != text and asked.strip():
                out[f"{key}{QUESTION_SUFFIX}"] = asked
    return out


class AgendaLines:
    """BRIEF 854: every open item's line vector, warm, by the item's row; the
    vectors kept in `memory_vectors` (`agenda:<key>`, the words' hash)."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._lock = threading.Lock()
        #: curiosity key -> [words, hash, unit vector or None, saved]
        self._held: dict[str, list[Any]] = {}
        self._fresh: dict[str, Any] = {}
        self._gone: dict[str, str] = {}
        self._matrix: Any = None
        self._texts: dict[str, int] = {}
        self._stale = True
        self._dirty = True
        self.loaded = False
        #: Set by the keeper (`WarmMemory`): wakes it from any thread.
        self.wake: Callable[[], None] | None = None
        self.counters: dict[str, int] = {"loads": 0, "refreshes": 0, "kept_loaded": 0,
                                         "embedded": 0, "taken_fresh": 0, "persisted": 0,
                                         "dropped": 0, "calls": 0, "call_embedded": 0}

    # -- marks: any thread, no read -------------------------------------------

    def mark(self) -> None:
        self._dirty = True
        wake = self.wake
        if wake is not None:
            try:
                wake()
            except Exception:  # noqa: BLE001 - the next write wakes it
                log.debug("line repeat: the keeper was not woken", exc_info=True)

    # -- the reads and writes: a worker thread only ----------------------------

    def _kept(self) -> dict[str, tuple[str, Any]]:
        from ..context.warm_memory import VECTORS_TABLE, _from_blob, _json_list, _unit_rows

        read = getattr(self.store, "read_sql", None)
        if callable(read):
            sql, params = _kept_sql()
            got = read(sql, params)
            if not got or got[0][0] is None:
                return {}
            keys, hashes = _json_list(got[0][0]), _json_list(got[0][1])
            vectors, ok = _unit_rows(got[0][2])
            return {str(keys[i])[len(KEY_PREFIX):]: (str(hashes[i] or ""), vectors[i])
                    for i in range(min(len(keys), len(hashes), len(ok))) if ok[i]}
        out = {}
        for row in self.store.query(VECTORS_TABLE):
            key = str(row.get("key") or "")
            unit = _from_blob(row.get("vector"))
            if key.startswith(KEY_PREFIX) and unit is not None:
                out[key[len(KEY_PREFIX):]] = (str(row.get("text_hash") or ""), unit)
        return out

    def load(self) -> int:
        """The boot load: the open rows and their kept vectors, each taken
        when its words' hash still matches; a kept row whose item closed while
        the brain was down is deleted. The number held."""
        from ..context.warm_memory import text_hash

        rows = _held_rows(self.store)
        kept = self._kept()
        held: dict[str, list[Any]] = {}
        taken = 0
        for key, words in rows.items():
            digest = text_hash(words)
            got = kept.get(key)
            if got is not None and got[0] == digest:
                held[key] = [words, digest, got[1], True]
                taken += 1
            else:
                held[key] = [words, digest, None, False]
        with self._lock:
            self._held = held
            for key, (digest, _unit) in kept.items():
                if key not in rows:
                    self._gone[key] = digest
            self._stale = True
            self._dirty = False
            self.loaded = True
            self.counters["loads"] += 1
            self.counters["kept_loaded"] += taken
        self._take_fresh()
        self._delete_gone()
        return len(held)

    def refresh(self) -> int:
        """The open rows re-read (one read): a new item held (its vector a
        call already made, else embedded by the keeper), a changed one
        re-embedded, a closed one dropped with its kept row. The number
        changed."""
        if not self.loaded:
            return self.load()
        if not self._dirty:
            return 0
        from ..context.warm_memory import text_hash

        self._dirty = False
        rows = _held_rows(self.store)
        changed = 0
        with self._lock:
            for key in [k for k in self._held if k not in rows]:
                old = self._held.pop(key)
                if old[3]:
                    self._gone[key] = old[1]
                changed += 1
            for key, words in rows.items():
                old = self._held.get(key)
                if old is not None and old[0] == words:
                    continue
                if old is not None and old[3]:
                    self._gone.pop(key, None)
                self._held[key] = [words, text_hash(words), None, False]
                changed += 1
            if changed:
                self._stale = True
            self.counters["refreshes"] += 1
        self._take_fresh()
        self._delete_gone()
        return changed

    def _take_fresh(self) -> None:
        with self._lock:
            for item in self._held.values():
                if item[2] is None and item[0] in self._fresh:
                    item[2] = self._fresh[item[0]]
                    self._stale = True
                    self.counters["taken_fresh"] += 1

    def _delete_gone(self) -> None:
        from ..context.warm_memory import VECTORS_TABLE

        with self._lock:
            gone, self._gone = self._gone, {}
        if not gone:
            return
        delete = getattr(self.store, "delete_if", None)
        if not callable(delete):
            return
        try:
            done = delete(VECTORS_TABLE, {vector_key(k): {"text_hash": h}
                                          for k, h in gone.items()})
            self.counters["dropped"] += len(done)
        except Exception:  # noqa: BLE001 - the next boot finds it closed
            log.warning("line repeat: a closed item's vector was not deleted", exc_info=True)

    def unembedded(self, limit: int = HELD_BATCH) -> list[tuple[str, str]]:
        with self._lock:
            out = [(k, it[0]) for k, it in self._held.items() if it[2] is None]
        return out[:limit]

    def put(self, keys: Sequence[str], words: Sequence[str],
            vectors: Sequence[Sequence[float]]) -> int:
        from ..context.warm_memory import _unit

        put = 0
        with self._lock:
            for key, text, vector in zip(keys, words, vectors, strict=False):
                item = self._held.get(key)
                unit = _unit(vector)
                if item is None or unit is None or item[0] != text:
                    continue
                item[2], item[3] = unit, False
                put += 1
            if put:
                self._stale = True
                self.counters["embedded"] += put
        return put

    def persist(self) -> int:
        """Every held vector not yet kept, written under its row with its
        words' hash (the keeper's worker thread). The number written."""
        from ..context.warm_memory import VECTORS_TABLE, _blob, text_hash

        with self._lock:
            todo = [(k, it, it[0], it[2]) for k, it in self._held.items()
                    if it[2] is not None and not it[3]]
        put = 0
        for key, item, words, unit in todo:
            try:
                self.store.set(VECTORS_TABLE, vector_key(key),
                               {"text_hash": text_hash(words), "vector": _blob(unit)},
                               writer=WRITER)
            except Exception:  # noqa: BLE001 - kept at the next pass
                log.warning("line repeat: a held vector was not kept", exc_info=True)
                break
            with self._lock:
                if item[0] == words and item[2] is unit:
                    item[3] = True
                if self._held.get(key) is not item:
                    #: Closed (or changed) while this was written: the row goes.
                    self._gone[key] = text_hash(words)
            put += 1
        self.counters["persisted"] += put
        return put

    async def keep(self, gateway: Any) -> None:
        """One keeper step, on the loop (`WarmMemory.keep`): the marks applied
        and the rows written on a worker thread, what has no vector embedded
        at ambient priority (deferring to a reply). Raises only cancel."""
        await asyncio.to_thread(self.refresh)
        if gateway is not None and callable(getattr(gateway, "embed", None)):
            from ..scheduler.hold import embed_deferrable

            while True:
                batch = self.unembedded(HELD_BATCH)
                if not batch:
                    break
                made = await embed_deferrable(gateway, [w for _, w in batch],
                                              f"embed:{CONSUMER_HELD}",
                                              deadline_s=HELD_DEADLINE_S,
                                              priority=HELD_PRIORITY,
                                              tags={"consumer": CONSUMER_HELD})
                if not self.put([k for k, _ in batch], [w for _, w in batch], list(made)):
                    break
                await asyncio.to_thread(self.persist)
        await asyncio.to_thread(self.persist)
        #: A write made while this step ran is the next step's.
        await asyncio.to_thread(self._delete_gone)

    # -- the call's side: memory only -------------------------------------------

    def matrix(self) -> tuple[Any, dict[str, int]]:
        """The held unit vectors as one matrix and `{words: row}`."""
        import numpy as np

        from ..context.warm_memory import DIMENSIONS

        with self._lock:
            if self._stale:
                texts: dict[str, int] = {}
                rows = []
                for words, _digest, unit, _saved in self._held.values():
                    if unit is None or words in texts:
                        continue
                    texts[words] = len(rows)
                    rows.append(unit)
                self._matrix = (np.vstack(rows) if rows
                                else np.zeros((0, DIMENSIONS), dtype=np.float32))
                self._texts = texts
                self._stale = False
            return self._matrix, self._texts

    def offer(self, words: Sequence[str], units: Sequence[Any]) -> None:
        """The vectors a call made for its own lines, for the item it mints."""
        with self._lock:
            for text, unit in zip(words, units, strict=False):
                self._fresh.pop(text, None)
                self._fresh[text] = unit
            while len(self._fresh) > FRESH_MAX:
                self._fresh.pop(next(iter(self._fresh)))

    def health(self) -> dict[str, Any]:
        with self._lock:
            held = len(self._held)
            vectors = sum(1 for it in self._held.values() if it[2] is not None)
        return {"loaded": self.loaded, "held": held, "vectors": vectors, **self.counters}


#: BRIEF 854: the lines held for each store (`id(store)`; its `store` checked),
#: as `mind.reach.hold_words` holds reach's turn words.
_HELD: dict[int, AgendaLines] = {}


def hold(lines: AgendaLines) -> None:
    _HELD[id(lines.store)] = lines


def held_of(store: Any) -> AgendaLines | None:
    lines = _HELD.get(id(store))
    return lines if lines is not None and lines.store is store else None


class HeldVectors(Mapping[str, list[float]]):
    """BRIEF 854: what a call hands `repeat_of`: the new lines' vectors and,
    for each, its cosine with every held line from ONE matrix product
    (`cosine`); a line not held has no vector and is not compared."""

    def __init__(self, mine: Mapping[str, Any], scores: Mapping[str, Any],
                 texts: Mapping[str, int], matrix: Any) -> None:
        self._mine = dict(mine)
        self._scores = dict(scores)
        self._texts = texts
        self._matrix = matrix

    def cosine(self, line: str, other: str) -> float | None:
        scores = self._scores.get(line)
        row = self._texts.get(other)
        if scores is None or row is None:
            mine = self._mine.get(other)
            if scores is None or mine is None:
                return None
            return float(sum(float(a) * float(b) for a, b in
                             zip(self._mine[line], mine, strict=False)))
        return float(scores[row])

    def __getitem__(self, key: str) -> list[float]:
        if key in self._mine:
            return [float(x) for x in self._mine[key]]
        row = self._texts.get(key)
        if row is None:
            raise KeyError(key)
        return [float(x) for x in self._matrix[row]]

    def __iter__(self) -> Iterator[str]:
        yield from self._mine
        yield from (t for t in self._texts if t not in self._mine)

    def __len__(self) -> int:
        return len(self._mine) + sum(1 for t in self._texts if t not in self._mine)


async def line_vectors(store: Any, gateway: Any, lines: Iterable[Any], *,
                       now: float | None = None,
                       origin: str = "") -> Mapping[str, list[float]] | None:
    """The vectors `repeat_of` reads for each line to him `to_him_line` keeps
    among `lines`: those lines' own, embedded here (ONE call, only them), and
    every held open line's, as a matrix product (`HeldVectors`). None with no
    line to judge, no gateway or on any failure."""
    del now  # the held lines are the open rows as the keeper last read them
    kept = []
    for value in lines:
        #: BRIEF 740 (2): by the minting faculty's own rule (`origin`).
        line, _why = residents.to_him_line(value, origin=origin)
        if line and line not in kept:
            kept.append(line)
    embed = getattr(gateway, "embed", None)
    if not kept or embed is None:
        return None
    #: BRIEF 854b: a prefixed line's question without its head, beside it.
    for line in list(kept):
        asked = curiosity.question_of(line)
        if asked != line and asked.strip() and asked not in kept:
            kept.append(asked)
    try:
        import numpy as np

        from ..context.warm_memory import _unit

        held = held_of(store)
        matrix, texts = held.matrix() if held is not None else (None, {})
        todo = [t for t in kept if t not in texts]
        mine: dict[str, Any] = {t: matrix[texts[t]] for t in kept if t in texts}
        if todo:
            got = await embed(todo, deadline_s=EMBED_DEADLINE_S, priority=EMBED_PRIORITY,
                              tags={"consumer": CONSUMER})
            for text, vector in zip(todo, got or (), strict=False):
                unit = _unit(vector)
                if unit is not None:
                    mine[text] = unit
        if held is None:
            return {t: [float(x) for x in v] for t, v in mine.items()}
        held.counters["calls"] += 1
        held.counters["call_embedded"] += len(todo)
        held.offer(list(mine), list(mine.values()))
        #: The keeper re-reads the open rows after a call: an item minted or
        #: closed by another process wakes no hook.
        held.mark()
        scores = {}
        if len(texts) and mine:
            names = list(mine)
            product = matrix @ np.vstack([mine[n] for n in names]).T
            scores = {n: product[:, i] for i, n in enumerate(names)}
        return HeldVectors(mine, scores, texts, matrix)
    except Exception:  # noqa: BLE001 - a repeat unjudged never costs the line
        log.warning("line repeat: the lines were not embedded", exc_info=True)
        return None


#: BRIEF 859d: his asks and an ask's kept notes, judged by the same check.
CONSUMER_ASKED = "asked.line_repeat"


async def text_vectors(gateway: Any, texts: Sequence[str], *,
                       consumer: str = CONSUMER_ASKED) -> dict[str, list[float]] | None:
    """BRIEF 859d: `texts`' vectors in ONE embed call (707's embedder), as the
    plain mapping `curiosity`'s rule reads (`mind.asked.repeat_score`). None
    with nothing to embed, no gateway or on any failure: no repeat is judged
    and the ask or the note is kept as before. Never raises."""
    todo = [str(t) for t in dict.fromkeys(texts) if str(t or "").strip()]
    embed = getattr(gateway, "embed", None)
    if not todo or embed is None:
        return None
    try:
        from ..context.warm_memory import _unit

        got = await embed(todo, deadline_s=EMBED_DEADLINE_S, priority=EMBED_PRIORITY,
                          tags={"consumer": consumer})
        out: dict[str, list[float]] = {}
        for text, vector in zip(todo, got or (), strict=False):
            unit = _unit(vector)
            if unit is not None:
                out[text] = [float(x) for x in unit]
        return out or None
    except Exception:  # noqa: BLE001 - a repeat unjudged never costs the ask
        log.warning("line repeat: the asked lines were not embedded", exc_info=True)
        return None


__all__ = ["CONSUMER", "CONSUMER_ASKED", "AgendaLines", "HeldVectors", "held_of", "hold",
           "line_vectors", "text_vectors"]
