#!/usr/bin/env python3
"""Task 36 Part F: the distribution of face cosine, measured from the vectors.

THE BRIEF SAYS "from the rows since the repair (every identity resolution
carries its best cosine, or is made to)". No resolution row carries it --
`SELECT DISTINCT key FROM ledger, json_each(ledger.json) WHERE
source='perception'` has no cosine-shaped key -- so that reading would need a
code change and then days of waiting. It is not necessary: **the vectors are
still in the table**, and the cosine is a function of them. 44 prototypes
survive in the live store and the 68 the repair removed are in its archive, so
the whole distribution is recoverable tonight, from the same numbers the rules
compare.

THREE THRESHOLDS LIVE ON THIS QUANTITY AND TWO OF THEM ARE NOT THE SAME
QUANTITY, which is the first thing the results has to say:

  * `gallery.MATCH_THRESHOLD` 0.4 -- on `Match.score`, the **top-K mean**
    cosine of a face against a bank (`gallery.py:68,154`), not a single pair.
  * `persons.ANON_THETA` 0.48 -- on the ledger's own best single cosine, the
    bar under which a face re-mints as a new pid.
  * the absorb bar 0.6 -- on the same best single cosine, the bar over which a
    prototype joins a bank.

So 0.48 and 0.6 are directly comparable to what this script computes; 0.4 is
not, and task 35 C.4's "0.499 and 0.468" were ledger cosines, not gallery
scores. Mixing them is how a threshold gets "tuned" against the wrong numbers.

Usage:
    uv run --no-sync python bench/36/gx10-1/cosine_distribution.py \
        --live ~/.local/share/hexapod/hexapod.db \
        --archive ~/bench-archive/35/hexapod-pre-repair-20260913T2055Z.db

Both databases are opened READ-ONLY (`?mode=ro`). This script writes nothing
anywhere except the report it is asked for.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import sqlite3
import statistics as st
import datetime as dt
from collections import defaultdict

DIM = 512
BYTES = DIM * 4


def vectors(db: pathlib.Path) -> dict[str, list[tuple[str, list[float]]]]:
    """`person_key -> [(prototype key, unit vector)]`, straight from the table."""
    import struct
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT person_key, key, embedding FROM face_prototypes ORDER BY person_key, key"
        ).fetchall()
    finally:
        con.close()
    out: dict[str, list[tuple[str, list[float]]]] = defaultdict(list)
    for person_key, key, blob in rows:
        if not isinstance(blob, (bytes, bytearray)) or len(blob) != BYTES:
            raise SystemExit(f"{key}: embedding is {len(blob) if blob else 'NULL'} bytes, not {BYTES}")
        v = list(struct.unpack(f"<{DIM}f", blob))
        n = math.sqrt(sum(x * x for x in v))
        if n == 0:
            raise SystemExit(f"{key}: zero vector")
        out[person_key].append((key, [x / n for x in v]))
    return dict(out)


def cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def best_against(v: list[float], bank: list[tuple[str, list[float]]]) -> float:
    return max(cos(v, w) for _, w in bank)


def topk_mean(v: list[float], bank: list[tuple[str, list[float]]], k: int = 3) -> float:
    """`gallery.Match.score`: the mean of the top-K cosines, K = SCORE_TOPK 3."""
    scored = sorted((cos(v, w) for _, w in bank), reverse=True)
    top = scored[:k]
    return sum(top) / len(top)


def describe(name: str, values: list[float]) -> dict:
    v = sorted(values)
    if not v:
        return {"what": name, "n": 0}
    return {
        "what": name, "n": len(v),
        "min": round(v[0], 4), "p50": round(st.median(v), 4),
        "p95": round(v[min(len(v) - 1, int(len(v) * 0.95))], 4),
        "max": round(v[-1], 4), "mean": round(st.fmean(v), 4),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", required=True, type=pathlib.Path)
    ap.add_argument("--archive", required=True, type=pathlib.Path)
    ap.add_argument("--canonical", default="anon:450ed9",
                    help="the person_key of the enrolled human's bank")
    ap.add_argument("--report", type=pathlib.Path)
    args = ap.parse_args()

    live = vectors(args.live.expanduser())
    arch = vectors(args.archive.expanduser())
    canon = live.get(args.canonical) or arch.get(args.canonical)
    if not canon:
        raise SystemExit(f"no bank under {args.canonical}; live has {sorted(live)}")

    # WITHIN the enrolled bank: what "the same person" looks like. Each
    # prototype against the OTHERS, never against itself -- a vector's cosine
    # with itself is 1.0 and would only flatter the number.
    within = []
    for i, (_, v) in enumerate(canon):
        others = [p for j, p in enumerate(canon) if j != i]
        within.append(best_against(v, others))

    # RYAN'S OTHER PIDS, the ones the repair merged: every prototype of theirs
    # against the canonical bank. These are the re-mints -- the same face, an
    # hour apart -- and 8 of 12 were refused at the 0.6 absorb bar.
    #
    # EXCLUDE THE REPAIR'S OWN COPIES. `repair_one_bank.py` absorbed 8 of
    # 7e02e9's twelve into the canonical bank, so those vectors are in BOTH
    # banks and score exactly 1.0 against themselves. Counting them would put
    # a spike at the top of the "re-mint" population that is not a re-mint at
    # all -- it is the same vector twice. Dropped, and the count is reported.
    DUP = 0.99999
    merged = {}
    duplicates = 0
    for key, bank in sorted(live.items()):
        if key == args.canonical:
            continue
        cs = [best_against(v, canon) for _, v in bank]
        duplicates += sum(1 for c in cs if c >= DUP)
        merged[key] = [c for c in cs if c < DUP]

    # THE PHANTOMS the repair deleted, recovered from the archive: every
    # prototype of every bank that is gone from the live table. This is the
    # ghost-match risk the thresholds exist to hold off.
    phantoms = {}
    for key, bank in sorted(arch.items()):
        if key in live:
            continue
        phantoms[key] = [best_against(v, canon) for _, v in bank]

    # And the same three groups as the GALLERY sees them, which is a different
    # quantity: the top-3 mean rather than the best single pair.
    gallery_phantom = [topk_mean(v, canon) for bank in
                       (arch[k] for k in phantoms) for _, v in bank]
    gallery_merged = [topk_mean(v, canon) for bank in
                      (live[k] for k in merged) for _, v in bank]

    flat_merged = [c for cs in merged.values() for c in cs]
    flat_phantom = [c for cs in phantoms.values() for c in cs]

    report = {
        "at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00","Z"),
        "live_db": str(args.live),
        "archive_db": str(args.archive),
        "canonical": args.canonical,
        "canonical_prototypes": len(canon),
        "duplicates_excluded": duplicates,
        "duplicates_note": ("prototypes scoring >= 0.99999 against the canonical "
                            "bank: the repair's own absorbed copies, the same "
                            "vector in two banks, not a re-mint"),
        "thresholds": {
            "gallery.MATCH_THRESHOLD": 0.4,
            "gallery.MATCH_THRESHOLD_is_on": "Match.score, the top-3 MEAN cosine",
            "persons.ANON_THETA": 0.48,
            "absorb_min_cos": 0.6,
            "both_of_those_are_on": "the best SINGLE cosine",
        },
        "best_single_cosine": [
            describe("within the enrolled bank (same person, leave-one-out)", within),
            describe("Ryan's merged pids against his bank (re-mints)", flat_merged),
            describe("deleted phantom banks against his bank (ghost risk)", flat_phantom),
        ],
        "top3_mean_cosine": [
            describe("Ryan's merged pids, as the gallery scores them", gallery_merged),
            describe("phantoms, as the gallery scores them", gallery_phantom),
        ],
        "per_pid_best_single": {
            **{k: describe(k, v) for k, v in merged.items()},
            **{k: describe(k + " (deleted)", v) for k, v in phantoms.items()},
        },
        "separation": {},
    }

    # THE ONLY QUESTION A THRESHOLD ANSWERS: does any bar separate the two
    # populations? Reported as the count each bar would get wrong, in both
    # directions, rather than as a recommendation.
    for bar in (0.4, 0.45, 0.48, 0.5, 0.55, 0.6):
        report["separation"][f"{bar:.2f}"] = {
            "re-mints below it (a re-mint refused, the drift we see)":
                sum(1 for c in flat_merged if c < bar),
            "of": len(flat_merged),
            "phantoms above it (a ghost matched to him)":
                sum(1 for c in flat_phantom if c >= bar),
            "of_phantoms": len(flat_phantom),
        }

    text = json.dumps(report, indent=2)
    if args.report:
        args.report.expanduser().write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
