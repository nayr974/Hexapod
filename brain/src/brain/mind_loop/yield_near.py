"""BRIEF 712 (1): a finding's MEANING against what its record already holds.

`mind.recent_yield` holds the rule; this is the half that reads vectors, so it
lives brain-side beside `context.findings`. No new model call and no new
vector: a finding is embedded for recall at its write (566's
`finding_vectors`, bge-small, the embedder 707 uses), and this reads that
vector and the vectors of the record's EARLIER findings (the same question's
`curiosity.finding` rows; the same goal's `goals.lookup` rows) and keeps the
nearest cosine on that pass's entry. At or over `recent_yield.NEAR_BAR` the
finding is a re-statement, however its words differ: not new.

Called after the vectors are written: the inner life's `_embed_findings` (a
pass's DETAILs) and the reflective lane's lookup step (`reflective.
run_reading`'s embed). Never raises; a nearness unread leaves the words'
judgement standing.
"""

from __future__ import annotations

import logging
import math
from array import array
from collections.abc import Mapping, Sequence
from typing import Any

log = logging.getLogger(__name__)


def floats(raw: Any) -> list[float]:
    """A vector as `finding_vectors` returns it (float32 bytes) or a list."""
    if isinstance(raw, (bytes, bytearray, memoryview)):
        return list(array("f", bytes(raw)))
    return [float(x) for x in raw] if isinstance(raw, (list, tuple)) else []


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if not na or not nb:
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=False)) / (na * nb)


def _vectors(store: Any, ids: Sequence[int]) -> dict[int, list[float]]:
    from ..context import findings

    if not ids:
        return {}
    rows = store.query(findings.VECTORS, where={"source_table": "ledger",
                                                "source_id": [int(i) for i in ids]})
    return {int(r["source_id"]): floats(r.get("embedding")) for r in rows}


def _earlier(store: Any, payload: Mapping[str, Any], row_id: int) -> list[int]:
    """The ids of the same record's findings before `row_id`."""
    from ..context import findings

    event = payload.get("event")
    if event == findings.CURIOSITY_EVENT:
        source, field = findings.CURIOSITY_SOURCE, "key"
    elif event == findings.LOOKUP_EVENT:
        source, field = findings.LOOKUP_SOURCE, "goal"
    else:
        return []
    mine = str(payload.get(field) or "")
    rows = store.query("ledger", where={"source": source, "event": event,
                                        "id": {"<": int(row_id)}}, order="id")
    out = []
    for row in rows:
        body = row.get("json")
        if isinstance(body, Mapping) and str(body.get(field) or "") == mine \
                and isinstance(body.get(findings.TEXT_FIELD), str):
            out.append(int(row["id"]))
    return out


def refine_rows(store: Any, ids: Sequence[int]) -> int:
    """Each finding row in `ids`: its nearest cosine to its record's earlier
    findings onto that pass's entry. Returns how many entries it moved."""
    from mind import goals, recent_yield

    from ..context import findings

    moved = 0
    for row_id in ids:
        try:
            got = store.query("ledger", where={"id": int(row_id)})
            body = got[0].get("json") if got else None
            if not isinstance(body, Mapping):
                continue
            earlier = _earlier(store, body, int(row_id))
            vectors = _vectors(store, [int(row_id), *earlier])
            mine = vectors.get(int(row_id))
            near = [cosine(mine, vectors[i]) for i in earlier if i in vectors] if mine else []
            if not near:
                continue
            pass_id = str(round(float(body.get("at") or 0.0), 3))
            if body.get("event") == findings.CURIOSITY_EVENT:
                moved += recent_yield.refine(store, str(body.get("key") or ""),
                                             pass_id=pass_id, cosine=max(near))
            else:
                moved += goals.refine_yield(store, str(body.get("goal") or ""),
                                            pass_id=pass_id, cosine=max(near))
        except Exception:  # noqa: BLE001 - the words' judgement stands
            log.warning("yield near: finding %s was not read", row_id, exc_info=True)
    return moved


__all__ = ["cosine", "floats", "refine_rows"]
