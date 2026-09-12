"""The enrolment gallery, and what this box actually holds. Task 31 Part B.1.

THE MATCH RULE IS A CARRY. `docs/rules/perception.md` section 2, "Gallery
match" (`config.py:25`, `31-33`; `gallery.py:193-215`):

    cosine `>= MATCH_THRESHOLD 0.4` names the frame; score = mean of top-
    `SCORE_TOPK = 3` sims per person

with the reason "Top-K mean is more robust than max against a single outlier
embedding in the gallery" (`gallery.py:197-201`). Both numbers are below,
verbatim, and the brief asks for them by name.

ONE THING IN THAT ROW COULD NOT BE DONE, AND IT IS RECORDED RATHER THAN FUDGED.
Section 2's "Strict entry" row carries the 0.40 floor with the note "carry;
**re-measure the 0.40 floor on the new embedder**". There is no new embedder:
rules 11 names AdaFace IR-101 MS1MV2 and that is exactly what `embed_faces.py`
runs, from the author's own MS1MV2 weights -- the same network in the same
embedding space, moved from CoreML/CPU to TensorRT. What changed is the runtime,
not the model, so the threshold is not re-derived; what a runtime change *can*
move is numerics, and that is measurable and was measured (the TensorRT-vs-CUDA
EP cosine agreement is in the results file). Re-measuring the floor itself needs
a gallery of real faces with known labels, and this box has none -- see below --
so it is an open item for Phase 7's enrolment tool and is listed as one.

WHAT THE STORE HOLDS: NO ENROLLED FACES, SO IDENTITY IS ANONYMOUS FOR THIS
SLICE. The brief: "the enrolment set is whatever the store already holds
(`entities` of kind person with embeddings, if any; otherwise identity is
anonymous for this slice and enrolment is Phase 7's tool). ... Do not invent an
enrolment path." Checked on 2026-09-12 against
`~/.local/share/hexapod/hexapod.db`:

  * `entities` holds four rows, two of kind `person` -- `person:ryan` and
    `person:unknown-2` -- and **both were written by `bench.11.partD.fixture`**.
    They are task 11's test fixtures, they carry x/y/z/yaw and confidence and
    nothing resembling a face, and `entities` has no embedding column at all
    (`docs/contracts/store.md`).
  * the `embeddings` table is a sqlite-vec `vec0` virtual table declared
    `FLOAT[384]`, and `store.md:78` says what goes in it: "`text`,
    `source_table`, `source_id`, `embedding` (**bge-small**, 384 floats)",
    written "only by the brain's recall module" (`store.md:576`). A 512-d face
    vector cannot be stored there -- the width is wrong by construction, not
    merely unused.

So the gallery is empty, `load_gallery` says so with that reason attached, and
every face this slice sees is anonymous. `Gallery.match` still exists and is
still tested, because Phase 7 fills it and the rule must already be the rule
when it does.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)

#: rules 2, "Gallery match" (`config.py:25`): cosine `>= 0.4` names the frame.
#: CARRY.
MATCH_THRESHOLD = 0.4

#: rules 2, same row (`config.py:31-33`): score is the mean of the top-3
#: similarities for that person. CARRY.
SCORE_TOPK = 3


@dataclass(frozen=True)
class Match:
    """A named face. `score` is the top-K mean, not the best single cosine."""

    label: str
    key: str
    score: float
    best: float
    n_compared: int

    def as_dict(self) -> dict[str, Any]:
        return {"label": self.label, "key": self.key,
                "score": round(self.score, 4), "best": round(self.best, 4),
                "n": self.n_compared}


class Gallery:
    """Enrolled people, each with one or more L2-normalised 512-d vectors."""

    def __init__(self, people: dict[str, Any] | None = None,
                 labels: dict[str, str] | None = None,
                 *, provenance: dict[str, Any] | None = None) -> None:
        self._people = dict(people or {})
        self._labels = dict(labels or {})
        self.provenance = dict(provenance or {})

    def __len__(self) -> int:
        return len(self._people)

    @property
    def is_empty(self) -> bool:
        return not self._people

    def keys(self) -> list[str]:
        return list(self._people)

    def match(self, embedding) -> Match | None:
        """The best person at or above the threshold, or None.

        Cosine is a dot product here because both sides are unit vectors
        (`embed_faces.l2_normalise`, and rules 11's "512-d L2-normalized").
        """
        import numpy as np

        if self.is_empty:
            return None
        query = np.asarray(embedding, dtype=np.float32).reshape(-1)
        best: Match | None = None
        for key, bank in self._people.items():
            sims = np.asarray(bank, dtype=np.float32).reshape(-1, query.shape[0]) @ query
            if sims.size == 0:
                continue
            top = np.sort(sims)[::-1][:SCORE_TOPK]
            score = float(top.mean())
            if score < MATCH_THRESHOLD:
                continue
            if best is None or score > best.score:
                best = Match(label=self._labels.get(key, key), key=key, score=score,
                             best=float(sims.max()), n_compared=int(sims.size))
        return best

    def describe(self) -> dict[str, Any]:
        return {
            "people": len(self._people),
            "vectors": sum(len(v) for v in self._people.values()),
            "match_threshold": MATCH_THRESHOLD,
            "score_topk": SCORE_TOPK,
            **self.provenance,
        }


#: What `load_gallery` reports when the store holds no faces. Kept as a
#: constant so the ledger row, the tests and the results file quote one string.
NO_ENROLMENT = (
    "no enrolled face embeddings in the store: `entities` has no embedding "
    "column (docs/contracts/store.md) and the `embeddings` vec0 table is "
    "FLOAT[384] bge-small text vectors written only by the brain's recall "
    "module, which cannot hold a 512-d face vector. Identity is anonymous for "
    "this slice; enrolment is Phase 7's tool (brief B.1)."
)


def load_gallery(query: Callable[..., list[dict]] | None = None) -> Gallery:
    """Whatever the store already holds -- which today is nothing.

    Takes the same `query(table, where=, order=, limit=)` callable
    `ingest_head.StoreIdleProbe` takes, so the socket client, an in-process
    `Store` and a test stub all fit. **No enrolment path is invented here**: if
    a person row ever carries face vectors this reads them, and until then it
    reports an empty gallery with the reason attached rather than inventing a
    file, a directory or a format that Phase 7 would then have to undo.
    """
    provenance: dict[str, Any] = {"source": "store.entities", "reason": NO_ENROLMENT}
    people: dict[str, Any] = {}
    labels: dict[str, str] = {}
    if query is None:
        provenance["queried"] = False
        return Gallery(people, labels, provenance=provenance)

    try:
        rows = query("entities", where={"kind": "person"}, order="id asc", limit=500)
    except Exception as exc:  # noqa: BLE001 -- an unreachable store is not an empty one
        provenance["queried"] = False
        provenance["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("perception.gallery: entities query failed: %s", exc)
        return Gallery(people, labels, provenance=provenance)

    provenance["queried"] = True
    provenance["person_rows"] = len(rows)
    provenance["writers"] = sorted({str(r.get("writer")) for r in rows})
    for row in rows:
        vectors = row.get("embeddings") or row.get("embedding")
        if not vectors:
            continue
        key = str(row.get("key") or row.get("id"))
        people[key] = vectors if isinstance(vectors[0], (list, tuple)) else [vectors]
        labels[key] = str(row.get("label") or key)
    if people:
        provenance["reason"] = "loaded from store.entities"
    return Gallery(people, labels, provenance=provenance)


__all__ = [
    "MATCH_THRESHOLD", "NO_ENROLMENT", "SCORE_TOPK", "Gallery", "Match",
    "load_gallery",
]
