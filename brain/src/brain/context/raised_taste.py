"""BRIEF 949: the raised taste at the turn, chosen by code alone (design 3.3 (1)).

The standing tastes' vectors are held WARM in this process (`TasteVectors`),
one unit row per occasion (`mind.taste_raised.sources`: the label and his
words that drew the reaction; the label alone only where no occasion has
words of his). At his turn his utterance -- the short ones quick recall skips
included -- is embedded ONCE IN PROCESS (the gateway's own bge-small
embedder's `encode`, about 3 ms; no engine, no gateway call) and put to the
matrix; the nearest taste at or over `taste_raised.NEAR_FLOOR` is the raised
taste, one at most (`match`). Turn-latency invariant 25: the match with its
embed is under 5 ms at p99 and calls no engine.

THE KEEPER'S SIDE (`refresh`, `embed_missing`) runs off the turn: it reads
the whole `mind.taste` row (the occasions are not on the standing row) and
the turns that drew each occasion, on a worker thread, and embeds what has
no vector at the ambient priority. A refresh keeps every vector whose text
is unchanged.

NOT WIRED INTO THE REPLY PATH (brief 949's build order: the parent runs the
bars first). The pieces are here and in `mind.taste_raised`; the bar tools
(`tools/replay_949_bar.py`) drive them read-only.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

log = logging.getLogger("brain.context.raised_taste")

#: The gateway consumer tag of the keeper's embeds.
CONSUMER = "raised_taste.warm"
ITEM_PRIORITY = 2
EMBED_BATCH = 32
ITEM_EMBED_DEADLINE_S = 30.0
DIMENSIONS = 384

Encode = Callable[[Sequence[str]], Sequence[Sequence[float]]]


class TasteVectors:
    """The standing tastes' occasion vectors and the live state they came from."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state: dict[str, Any] = {}
        self.sources: list[Any] = []
        #: text -> unit vector (numpy), kept across refreshes
        self._vectors: dict[str, Any] = {}
        self._matrix: Any = None
        self._keys: list[str] = []
        self.loaded_at: float | None = None

    # -- the keeper ---------------------------------------------------------

    def refresh_from(self, state: Mapping[str, Any], *, words: Callable[[Mapping[str, Any]], str],
                     now: float | None = None) -> int:
        """Rebuild the sources from a whole taste row; returns how many."""
        from mind import taste_raised

        at = time.time() if now is None else float(now)
        srcs = []
        for key, row in taste_raised.standing(state, at):
            srcs.extend(taste_raised.sources(state, key, row, words=words))
        with self._lock:
            self.state = dict(state)
            self.sources = srcs
            self._rebuild()
            self.loaded_at = at
        return len(srcs)

    def refresh(self, store: Any, *, session_id: str, now: float | None = None) -> int:
        """`refresh_from` the store's whole `mind.taste` row (a worker thread)."""
        from mind import taste, taste_raised

        state = taste.load(store)
        return self.refresh_from(
            state, now=now,
            words=lambda occ: taste_raised.drew_words(store, session_id=session_id,
                                                      occasion=occ))

    def missing(self) -> list[str]:
        with self._lock:
            return [s.text for s in self.sources if s.text not in self._vectors]

    def put(self, texts: Sequence[str], vectors: Sequence[Sequence[float]]) -> int:
        import numpy as np

        n = 0
        with self._lock:
            for text, vec in zip(texts, vectors, strict=False):
                v = np.asarray(vec, dtype=np.float32)
                norm = float(np.linalg.norm(v))
                if v.ndim != 1:
                    continue
                self._vectors[str(text)] = v / norm if norm else v
                n += 1
            self._rebuild()
        return n

    def embed_with(self, encode: Encode) -> int:
        """Embed every source with no vector, in batches (the tools, a test)."""
        todo = self.missing()
        done = 0
        for i in range(0, len(todo), EMBED_BATCH):
            chunk = todo[i:i + EMBED_BATCH]
            done += self.put(chunk, encode(chunk))
        return done

    async def embed_missing(self, gateway: Any) -> int:
        """The keeper's embeds, at the ambient priority."""
        todo = self.missing()
        done = 0
        for i in range(0, len(todo), EMBED_BATCH):
            chunk = todo[i:i + EMBED_BATCH]
            got = await gateway.embed(chunk, priority=ITEM_PRIORITY,
                                      deadline_s=ITEM_EMBED_DEADLINE_S,
                                      tags={"consumer": CONSUMER})
            done += self.put(chunk, got)
        return done

    def _rebuild(self) -> None:
        import numpy as np

        rows, keys = [], []
        for s in self.sources:
            v = self._vectors.get(s.text)
            if v is not None:
                rows.append(v)
                keys.append(s.key)
        self._matrix = np.vstack(rows).astype(np.float32) if rows else None
        self._keys = keys
        live = {s.text for s in self.sources}
        for text in [t for t in self._vectors if t not in live]:
            del self._vectors[text]

    # -- the turn -----------------------------------------------------------

    def scores(self, vector: Sequence[float]) -> list[tuple[str, float]]:
        """Every occasion vector's cosine with `vector` (a unit vector)."""
        import numpy as np

        with self._lock:
            matrix, keys = self._matrix, list(self._keys)
        if matrix is None:
            return []
        q = np.asarray(vector, dtype=np.float32)
        norm = float(np.linalg.norm(q))
        if norm:
            q = q / norm
        sims = matrix @ q
        return list(zip(keys, (float(x) for x in sims), strict=True))

    def match_vector(self, vector: Sequence[float], *, floor: float | None = None,
                     now: float | None = None) -> Any:
        """The raised taste of a vector, or None."""
        from mind import taste_raised

        got = taste_raised.best(self.scores(vector),
                                taste_raised.NEAR_FLOOR if floor is None else floor)
        if got is None:
            return None
        with self._lock:
            state = self.state
        return taste_raised.raised_of(state, got[0], got[1],
                                      time.time() if now is None else float(now))

    def health(self) -> dict[str, Any]:
        from mind import taste_raised

        with self._lock:
            return {"sources": len(self.sources), "vectors": len(self._keys),
                    "tastes": len({s.key for s in self.sources}),
                    "made_from": taste_raised.made_from(self.sources),
                    "loaded_at": self.loaded_at}


def match(vectors: TasteVectors, text: str, encode: Encode, *, floor: float | None = None,
          now: float | None = None, vector: Sequence[float] | None = None) -> Any:
    """THE TURN'S MATCH: his words embedded in process (`encode`, the
    embedder's own `encode(texts)`, no query prefix, as the occasions are:
    a symmetric nearness; never an engine), then the matrix. Blocking and
    CPU-bound: the turn calls it on a worker thread. None for no words or
    nothing near.

    `vector`: his words' vector when the turn already makes it, so the turn
    pays ONE embed: the engine's own row embed of his turn (`RunEngine.
    _embed_row` -> `recall.embed_turn`, the same words, no prefix, spawned at
    his commit). Measured on gx10-2 (bge-small, 2 threads, 12-12): a 7 to 20
    character turn embeds in 2.6 to 3.7 ms at the median (p98 under 3.8), a
    40 to 70 character one in 4.0 to 5.1 ms (p98 to 5.6), and the query
    prefix adds 1.5 to 1.8 ms to either (invariant 25)."""
    words = " ".join(str(text or "").split())
    if not words or vectors._matrix is None:
        return None
    if vector is None:
        (vector,) = encode([words])
    return vectors.match_vector(vector, floor=floor, now=now)


__all__ = ["CONSUMER", "TasteVectors", "match"]
