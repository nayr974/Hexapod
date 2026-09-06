#!/usr/bin/env python3
"""Task 11 Part C: recall latency, on the store as it is and at 50,000 rows.

    uv run python bench/11/partC/recall_timing.py > bench/11/partC/recall-timing.txt

Two arms, the same `brain.context.recall.recall` call in both:

* **live** -- a `sqlite3` backup of `~/.local/share/hexapod/hexapod.db` taken
  through a read-only connection while the brain unit keeps running (the online
  backup API, so no WAL surgery and no restart; CLAUDE.md, "Stop processes by
  PID" -- nothing is stopped here at all). Every `turns` row in the copy is
  embedded with the real bge-small, which is what the brain will do at write
  time from now on, and the queries are ten real questions about what is in it.
* **50k** -- `bench/08/store_timing.py`'s generator, verbatim word list and
  sentence shape, so this number and task 08's are about the same corpus. The
  first `REAL_ROWS` embeddings are the real model over the generated text; the
  rest are random unit vectors. **Why the mix:** 50,000 real embeddings is
  about three minutes of CPU and would measure the embedder, which arm 1
  already measures per call; what this arm is for is the *store* legs at 50,000
  rows, and sqlite-vec's brute-force scan costs the same per row whatever the
  row holds. The real slice is there so the returned neighbours are real
  neighbours and the merge does real work. Which rows are which is printed.

Embed time and query time are reported separately, per the brief: the embed is
a constant (one forward pass of a 12-layer 384-wide BERT) and the store legs
grow with the corpus, so a single total would hide which one is moving.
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

from brain.context.recall import DEADLINE_S, K_FTS, K_VEC, recall, write_embeddings_for
from brain.gateway import MODEL_REPO, MODEL_REVISION, BgeSmallEmbedder
from brain.store import EMBEDDING_DIM, Store

LIVE_DB = Path("~/.local/share/hexapod/hexapod.db").expanduser()
ROWS = 50_000
REAL_ROWS = 2_000
TRIALS = 50

# bench/08/store_timing.py's generator, carried verbatim.
WORDS = (
    "kettle boiling window rain hallway camera charger cushion doorway lamp "
    "coffee ryan reachy garden hexapod battery tuesday quiet music kitchen "
    "shoulder gimbal spark microphone speaker corridor evening morning table"
).split()

# Ten questions of the shape a person asks out loud, all over the trigger
# length, each mentioning words the corpus has.
QUERIES = [
    "what did I say about the kettle in the kitchen last time",
    "did you notice anything about the camera in the hallway",
    "where did I leave the charger for the battery",
    "what happened with the microphone and the speaker in the evening",
    "remind me what we said about the garden and the rain",
    "was there something about the doorway lamp being on",
    "did the gimbal on the shoulder come up at all",
    "what did reachy say about the music in the morning",
    "anything about the coffee table by the window",
    "tell me what tuesday looked like in the corridor",
]


def sentence(rng: random.Random) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(8, 20)))


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1))))
    return ordered[index]


def backing_store(path: Path) -> str:
    try:
        out = subprocess.run(
            ["findmnt", "-no", "FSTYPE,SOURCE", "-T", str(path)],
            capture_output=True, text=True, check=True,
        ).stdout.split()
        return " on ".join(reversed(out)) if out else "unknown filesystem"
    except Exception:
        return "unknown filesystem"


def git_head() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
            check=True, cwd=Path(__file__).resolve().parents[2],
        ).stdout.strip()
    except Exception:
        return "unknown"


def online_backup(source: Path, target: Path) -> None:
    """A consistent copy of a database another process is writing to.

    `sqlite3`'s online backup API through a read-only connection: it takes the
    WAL into account, needs no write lock on the source, and the brain unit
    never notices. Copying the three files by hand would not be safe.
    """
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def measure(store: Store, embedder: BgeSmallEmbedder, queries: list[str],
            trials: int) -> tuple[list[float], list[float], list[int], int]:
    """Run `recall` `trials` times; return embed ms, query ms, hit counts, truncations."""
    embed_ms: list[float] = []
    query_ms: list[float] = []
    hits: list[int] = []
    truncated = 0
    for i in range(trials):
        result = recall(
            store,
            queries[i % len(queries)],
            embed=lambda text: embedder.encode([text], query=True)[0],
            deadline_s=DEADLINE_S,
        )
        embed_ms.append(result.embed_ms)
        query_ms.append(result.query_ms)
        hits.append(len(result.hits))
        truncated += int(result.truncated)
    return embed_ms, query_ms, hits, truncated


def table(name: str, embed_ms: list[float], query_ms: list[float]) -> None:
    total = [e + q for e, q in zip(embed_ms, query_ms, strict=True)]
    print(f"{name}")
    print("  leg                     p50 ms    p95 ms     max ms")
    for label, series in (("embed (bge-small)", embed_ms), ("store legs", query_ms),
                          ("recall, end to end", total)):
        print(f"  {label:<20} {percentile(series, 0.50):8.2f} "
              f"{percentile(series, 0.95):9.2f} {max(series):10.2f}")
    p95 = percentile(total, 0.95)
    print(f"  budget {DEADLINE_S * 1000:.0f} ms: p95 uses {p95 / (DEADLINE_S * 1000) * 100:.1f} %, "
          f"{DEADLINE_S * 1000 - p95:.1f} ms spare")
    print()


def main() -> int:
    rng = random.Random(20260906)
    started = dt.datetime.now(dt.UTC)
    workdir = Path(tempfile.mkdtemp(prefix="hexapod-recall-timing-"))

    embedder = BgeSmallEmbedder()
    load_s = embedder.load()
    embedder.encode(["warm the graph"], query=True)  # first call allocates arenas

    print("# Task 11 Part C: recall latency")
    print()
    print(f"date (UTC)        : {started.isoformat(timespec='seconds')}")
    print(f"host              : {platform.node()} ({platform.machine()})")
    print(f"kernel            : {platform.release()}")
    print(f"python            : {sys.version.split()[0]}")
    print(f"sqlite3 library   : {sqlite3.sqlite_version}")
    print(f"sqlite-vec        : {getattr(sqlite_vec, '__version__', 'unknown')}")
    import onnxruntime
    print(f"onnxruntime       : {onnxruntime.__version__} (CPUExecutionProvider, "
          f"{embedder.threads} intra-op threads)")
    print(f"embedder          : {MODEL_REPO} @ {MODEL_REVISION}")
    print(f"                    onnx/model.onnx 133,093,490 B, fp32, 384-d, CLS pooled + L2")
    print(f"embedder load     : {load_s * 1000:.0f} ms (once, at brain start)")
    print(f"repo commit       : {git_head()}")
    print("command           : uv run python bench/11/partC/recall_timing.py")
    print(f"recall shape      : vector top-{K_VEC} (cosine, min_score 0.35) + turns_fts "
          f"top-{K_FTS} + ledger_fts top-{K_FTS}, merged")
    print(f"trials            : {TRIALS} per arm, cycling {len(QUERIES)} spoken-shaped queries")
    print()

    # ---------------------------------------------------------------- arm 1
    print("## Arm 1: the store as it is")
    print()
    live_copy = workdir / "live.db"
    if not LIVE_DB.is_file():
        print(f"  SKIPPED: no store at {LIVE_DB}")
        print()
    else:
        online_backup(LIVE_DB, live_copy)
        print(f"  source            : {LIVE_DB} ({LIVE_DB.stat().st_size / 1e6:.2f} MB), "
              "copied with sqlite3's online backup API through a read-only")
        print("                      connection; the brain unit kept running and was not "
              "signalled.")
        with Store.open(live_copy) as store:
            turns = store.query("turns")
            ledger_rows = store.query("ledger")
            t0 = time.perf_counter()
            embedded = 0
            for row in turns:
                if write_embeddings_for(
                    store, "turns", int(row["id"]), row["text"] or "",
                    embed=lambda text: embedder.encode([text])[0],
                ):
                    embedded += 1
            fill_s = time.perf_counter() - t0
            print(f"  rows              : {len(turns):,} turns, {len(ledger_rows):,} ledger, "
                  f"{embedded:,} embeddings written into the copy")
            print(f"  backfill          : {fill_s:.1f} s for {embedded:,} real bge embeddings "
                  f"({fill_s / max(embedded, 1) * 1000:.1f} ms/row, embed + store)")
            print(f"  schema version    : {store.schema_version} "
                  "(the copy is migrated to 0004; the live file is untouched)")
            print()
            embed_ms, query_ms, hits, truncated = measure(store, embedder, QUERIES, TRIALS)
            print(f"  hits per call     : min {min(hits)}, median "
                  f"{int(statistics.median(hits))}, max {max(hits)}; "
                  f"{truncated} of {TRIALS} hit the {DEADLINE_S:.1f} s deadline")
            print()
            table("  latency", embed_ms, query_ms)

    # ---------------------------------------------------------------- arm 2
    print("## Arm 2: 50,000 synthetic rows")
    print()
    synth = workdir / "synth.db"
    ingest_start = time.perf_counter()
    with Store.open(synth) as store:
        real_slice: list[str] = []
        for index in range(ROWS):
            text = sentence(rng)
            turn_id = store.append(
                "turns",
                {"session_id": "bench", "turn_seq": index,
                 "role": "user" if index % 2 else "assistant",
                 "text": text, "source": "voice"},
                writer="bench.11.partC",
            )
            if index < REAL_ROWS:
                real_slice.append(text)
                vector = embedder.encode([text])[0]
            else:
                # A random unit vector: same width, same cost to scan.
                raw = [rng.gauss(0.0, 1.0) for _ in range(EMBEDDING_DIM)]
                norm = sum(v * v for v in raw) ** 0.5
                vector = [v / norm for v in raw]
            store.append(
                "embeddings",
                {"embedding": vector, "source_table": "turns", "source_id": turn_id,
                 "text": text},
                writer="bench.11.partC",
            )
        for index in range(500):
            store.append(
                "ledger",
                {"source": "perception",
                 "json": {"event": "room", "note": sentence(rng)}},
                writer="bench.11.partC",
            )
        ingest_s = time.perf_counter() - ingest_start
        size_mb = synth.stat().st_size / 1e6
        print(f"  rows              : {ROWS:,} turns + {ROWS:,} embeddings "
              f"({EMBEDDING_DIM} float32) + 500 ledger + both FTS5 indexes")
        print(f"  embeddings        : the first {REAL_ROWS:,} are REAL bge-small vectors over "
              f"the generated text;")
        print(f"                      the remaining {ROWS - REAL_ROWS:,} are RANDOM unit "
              "vectors (see the module docstring).")
        print(f"  ingest            : {ingest_s:.1f} s through Store.append")
        print(f"  database size     : {size_mb:.1f} MB on "
              f"{backing_store(workdir)}")
        print()
        embed_ms, query_ms, hits, truncated = measure(store, embedder, QUERIES, TRIALS)
        print(f"  hits per call     : min {min(hits)}, median "
              f"{int(statistics.median(hits))}, max {max(hits)}; "
              f"{truncated} of {TRIALS} hit the {DEADLINE_S:.1f} s deadline")
        print()
        table("  latency", embed_ms, query_ms)

    shutil.rmtree(workdir, ignore_errors=True)
    print("Both arms are recorded, not asserted: docs/contracts/store.md keeps the")
    print("50,000-row number in the results file and out of the test suite.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
