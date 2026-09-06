#!/usr/bin/env python3
"""Task 08 Part A: the one store measurement that is recorded, not asserted.

docs/contracts/store.md, Conformance tests, last bullet: "Recall query over
50,000 synthetic embeddings plus FTS5 returns in under 0.4 s on the GX10
(recorded, not asserted, on the Windows side)."

Builds a throwaway store in a temp directory, fills it with 50,000 turns and
50,000 random 384-float embeddings through the store's own API, then times the
two legs of recall (docs/rules/brain-core.md section 8, "Recall: legs": notes
top-3 by vector, transcript FTS top-2) and their sum, which is what the 0.4 s
budget covers.

    uv run python bench/08/store_timing.py > bench/08/store-timing.txt

Nothing here is asserted anywhere; tests/contract/test_store.py checks only that
the record exists.
"""

from __future__ import annotations

import datetime as dt
import platform
import random
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import sqlite_vec

from brain.store import EMBEDDING_DIM, Store

ROWS = 50_000
TRIALS = 50
VEC_K = 3
FTS_K = 2

WORDS = (
    "kettle boiling window rain hallway camera charger cushion doorway lamp "
    "coffee ryan reachy garden hexapod battery tuesday quiet music kitchen "
    "shoulder gimbal spark microphone speaker corridor evening morning table"
).split()


def sentence(rng: random.Random) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(8, 20)))


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1))))
    return ordered[index]


def backing_store(path: Path) -> str:
    """The filesystem the temp database sits on -- the contract says NVMe."""
    try:
        out = subprocess.run(
            ["findmnt", "-no", "FSTYPE,SOURCE", "-T", str(path)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        return " on ".join(reversed(out)) if out else "unknown filesystem"
    except Exception:
        return "unknown filesystem"


def git_head() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).resolve().parents[2],
        ).stdout.strip()
    except Exception:
        return "unknown"


def main() -> int:
    rng = random.Random(20260906)
    workdir = Path(tempfile.mkdtemp(prefix="hexapod-store-timing-"))
    db = workdir / "hexapod.db"
    started = dt.datetime.now(dt.UTC)

    print("# Task 08 Part A: store recall timing, 50,000 rows")
    print()
    print(f"date (UTC)        : {started.isoformat(timespec='seconds')}")
    print(f"host              : {platform.node()} ({platform.machine()})")
    print(f"kernel            : {platform.release()}")
    print(f"python            : {sys.version.split()[0]}")
    print(f"sqlite3 library   : {sqlite3.sqlite_version}")
    print(f"sqlite-vec        : {getattr(sqlite_vec, '__version__', 'unknown')}")
    print(f"repo commit       : {git_head()}")
    print("command           : uv run python bench/08/store_timing.py")
    print(f"database          : {db} ({backing_store(workdir)}; deleted at exit)")
    print()

    ingest_start = time.perf_counter()
    with Store.open(db) as store:
        vec_version = store.pragma("journal_mode")  # touched so the handle is live
        for index in range(ROWS):
            turn_id = store.append(
                "turns",
                {
                    "session_id": "bench",
                    "turn_seq": index,
                    "role": "user" if index % 2 else "assistant",
                    "text": sentence(rng),
                    "source": "voice",
                },
                writer="bench.08",
            )
            store.append(
                "embeddings",
                {
                    "embedding": [rng.uniform(-1.0, 1.0) for _ in range(EMBEDDING_DIM)],
                    "source_table": "turns",
                    "source_id": turn_id,
                },
                writer="bench.08",
            )
        ingest_s = time.perf_counter() - ingest_start
        size_mb = db.stat().st_size / 1e6

        print(f"rows              : {ROWS:,} turns + {ROWS:,} embeddings "
              f"({EMBEDDING_DIM} float32) + the FTS5 index")
        print(f"ingest            : {ingest_s:.1f} s through Store.append "
              f"({2 * ROWS / ingest_s:,.0f} rows/s)")
        print(f"database size     : {size_mb:.1f} MB (journal_mode={vec_version})")
        print()

        vec_ms: list[float] = []
        fts_ms: list[float] = []
        both_ms: list[float] = []
        for _ in range(TRIALS):
            probe = [rng.uniform(-1.0, 1.0) for _ in range(EMBEDDING_DIM)]
            needle = rng.choice(WORDS)

            t0 = time.perf_counter()
            near = store.query("embeddings", where={"embedding": probe}, limit=VEC_K)
            t1 = time.perf_counter()
            hits = store.query("turns_fts", where={"turns_fts": needle}, order="rank", limit=FTS_K)
            t2 = time.perf_counter()

            assert len(near) == VEC_K
            assert len(hits) <= FTS_K
            vec_ms.append((t1 - t0) * 1e3)
            fts_ms.append((t2 - t1) * 1e3)
            both_ms.append((t2 - t0) * 1e3)

    shutil.rmtree(workdir, ignore_errors=True)

    print(f"trials            : {TRIALS} (a fresh random probe vector and a random "
          "FTS term each)")
    print()
    print("leg                          p50 ms    p95 ms     max ms")
    for name, series in (
        (f"sqlite-vec top-{VEC_K}", vec_ms),
        (f"FTS5 top-{FTS_K}", fts_ms),
        ("both legs (recall)", both_ms),
    ):
        print(f"{name:<26} {percentile(series, 0.50):8.2f} {percentile(series, 0.95):9.2f} "
              f"{max(series):10.2f}")
    print()
    print("recall budget     : 400 ms (REWRITE-PLAN.md 6.1, the voice path)")
    print(f"headroom at p95   : {400 - percentile(both_ms, 0.95):.1f} ms "
          f"({percentile(both_ms, 0.95) / 400 * 100:.1f} % of the budget used)")
    print(f"mean of both legs : {statistics.mean(both_ms):.2f} ms")
    print()
    print("Recorded, not asserted: docs/contracts/store.md puts this number in the")
    print("results file and keeps it out of the test suite.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
