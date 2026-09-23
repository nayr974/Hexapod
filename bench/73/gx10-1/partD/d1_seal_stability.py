#!/usr/bin/env python3
"""Task 73 D.1: what the history cut does to the seal, as numbers.

READ-ONLY.  The store is opened `mode=ro`; nothing is written, no request
leaves the box, and the engine is not touched -- which is also this script's
one fidelity limit, stated up front:

  THE TOKEN COUNTER IS A DETERMINISTIC WORD COUNTER, NOT THE ENGINE'S.
  `/tokenize` is a request to the engine and this brief sends none, so the
  BLOCK COUNTS below are in stub tokens and are not the live ones.  The
  BYTE-MOVEMENT result is not affected by that: in the `per_turn` layout a
  seal is `_sealed_text = aligned.text[len(base)+2:]` where `aligned.text` is
  `base + "\\n\\n" + per_turn_body() + filler`, and `per_turn_body()` is the
  previous `_sealed_text` plus the new lines.  It is append-only by
  construction, for any counter.  What this script establishes is that the
  CUT does not break that construction, and by how much the region shrinks.

WHY THE QUESTION IS ASKED AT ALL.  `docs/rules/turn-latency-invariants.md`,
task 70 A.3: the history region is sealed against the engine's block grid,
and a seal knocked off that grid cost ~800 ms on EVERY request the last time
it happened.  Part C's arm 1 -- which is where the 14.1 % -> 3.8 % came from
-- rebuilt the region from scratch with the promise rows removed and paid for
it: its first request read `cached 19200` against a 24,000-token seal, 4,800
tokens re-prefilled.  D.1 does not ship that shape.  It cuts at INGEST, so
the entry never enters `entries`, is never rendered into `_sealed_text`, and
no byte the engine already holds moves.  This measures that claim against the
live region of the night the fault was found.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time

sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")

from brain.context.align import PrefixAligner  # noqa: E402
from brain.context.history import (  # noqa: E402
    LAYOUT_PER_TURN,
    SessionHistory,
    is_bare_promise,
    opens_with_promise,
)

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

#: `BRAIN_PREFIX_BLOCK` on gx10-1, from `docs/tasks/73-promise-without-call.md`
#: D.2 ("BRAIN_PREFIX_BLOCK 1600").  The live base prefix sealed at 16,000
#: tokens on 2026-09-23T08:05:13 (`bench/73/gx10-1/partC/partC-results.md`).
BLOCK = 1600
BASE_TOKENS = 16_000
#: Generous: Part C's own rebuild of this window reached 5 blocks with reason
#: `grew`, never `ceiling`, so the live ceiling is not in play here.
MAX_BLOCKS = 12

#: The window Part C reconstructed: session `reachy`, day boundary 7238, the
#: five seals the 08:05:13 process took as the region grew (brain.log
#: 08:05:15 .. 08:08:22).  `bench/73/gx10-1/partC/recon3.py:STAGES`.
SESSION = "reachy"
BOUNDARY = 7238
STAGES = [7294, 7296, 7298, 7302, 7304]


def stub_tokens(text: str) -> int:
    """words / 0.75 -- `tests/rules/test_context.py`'s counter, deterministic
    and offline.  See the fidelity note in the module docstring."""
    return int(round(len(text.split()) / 0.75))


def base_text() -> str:
    """A stand-in aligned prefix of the right SIZE.  Its bytes are never
    compared; only `len(base_text)` matters, because the sealed region is the
    aligned text with the base cut off the front."""
    return "base " * (BASE_TOKENS * 3 // 4)


# ---------------------------------------------------------------- the ledger
def tool_calls_map(conn: sqlite3.Connection) -> dict[str, int]:
    """`run_id -> tool_loop.calls`, the whole table, for the offline replay.

    The production reader (`HistorySource.tool_calls_by_run`) takes a bounded
    30-second scan per promise turn instead; this is the same field read the
    cheap way because the script is not on the fold path.
    """
    out: dict[str, int] = {}
    for run, calls in conn.execute(
            "select json_extract(json,'$.run_id'), json_extract(json,'$.calls') "
            "from ledger where source='gateway' "
            "  and json_extract(json,'$.event')='tool_loop'"):
        if run is not None:
            out[str(run)] = out.get(str(run), 0) + (calls or 0)
    return out


# ------------------------------------------------------------- the two builds
def build(rows, calls, *, cut: bool):
    """Replay the five seals of the 08:05:13 process, with and without D.1."""
    region = SessionHistory(SESSION, block=BLOCK, max_blocks=MAX_BLOCKS,
                            layout=LAYOUT_PER_TURN)
    region.reset(BOUNDARY)
    aligner = PrefixAligner(stub_tokens, block=BLOCK)
    base = base_text()
    stages = []
    for upto in STAGES:
        batch = [r for r in rows if region.last_row_id < r["id"] <= upto]
        region.append_rows(batch, tool_calls_by_run=calls if cut else None)
        region.last_row_id = upto
        reseed = region.seal(base, BASE_TOKENS, aligner)
        stages.append({
            "upto_row": upto,
            "entries": len(region.entries),
            "blocks": reseed.blocks_after,
            "region_tokens": region.sealed_tokens,
            "filler_words": reseed.filler_words,
            "sealed_bytes": len(region._sealed_text),
            "promises_cut": region.promises_cut,
            "_sealed": region._sealed_text,
        })
    return region, stages


def main() -> None:
    conn = sqlite3.connect(DB, uri=True)
    calls = tool_calls_map(conn)

    # ---- 1. the population the cut acts on, over the WHOLE store ----------
    total = promises = cut_n = kept_n = norow_n = 0
    for text, run in conn.execute(
            "select text, run_id from turns "
            "where role='assistant' and text is not null"):
        total += 1
        if not opens_with_promise(text):
            continue
        promises += 1
        c = calls.get(str(run or ""))
        if c is None:
            norow_n += 1
        elif is_bare_promise(text, c):
            cut_n += 1
        else:
            kept_n += 1
    print("=== 1. what the shipped predicate would have cut, over the store ===")
    print("    query: select text, run_id from turns "
          "where role='assistant' and text is not null")
    print("           joined to ledger tool_loop rows on run_id (see "
          "tool_calls_map above)")
    print(f"  assistant turns in the store            : {total}")
    print(f"  opening with a look-it-up promise       : {promises}")
    print(f"    CUT  (a tool_loop row, calls == 0)    : {cut_n}")
    print(f"    kept (a tool_loop row, calls  > 0)    : {kept_n}")
    print(f"    kept (no tool_loop row -- the None rule): {norow_n}")
    print()

    # ---- 2. the live region of the night, cut and uncut -------------------
    rows = [dict(zip(("id", "ts", "role", "text", "run_id"), r, strict=False)) for r in
            conn.execute("select id, ts, role, text, run_id from turns "
                         "where session_id=? and id>? and id<=? order by id",
                         (SESSION, BOUNDARY, STAGES[-1]))]
    uncut_region, uncut = build(rows, calls, cut=False)
    cut_region, cut = build(rows, calls, cut=True)

    print("=== 2. the 2026-09-23 `reachy` region, rebuilt through its five "
          "seals ===")
    print("    (stub tokens -- see the fidelity note at the top of this file)")
    print(f"{'upto':>6} | {'entries':>18} | {'blocks':>11} | "
          f"{'region tokens':>15} | {'sealed bytes':>15} | cut")
    for u, c in zip(uncut, cut, strict=False):
        print(f"{u['upto_row']:>6} | {u['entries']:>8} -> {c['entries']:<7} | "
              f"{u['blocks']:>4} -> {c['blocks']:<4} | "
              f"{u['region_tokens']:>6} -> {c['region_tokens']:<6} | "
              f"{u['sealed_bytes']:>6} -> {c['sealed_bytes']:<6} | "
              f"{c['promises_cut']}")
    print()

    # ---- 3. THE SEAL NUMBER ----------------------------------------------
    def moved(stages):
        return sum(1 for a, b in zip(stages, stages[1:], strict=False)
                   if not b["_sealed"].startswith(a["_sealed"]))

    print("=== 3. seal stability: how often a seal moved a byte the engine "
          "already held ===")
    print(f"  seals taken                                   : {len(STAGES)}")
    print(f"  sealed prefixes NOT extended (uncut, control) : {moved(uncut)}"
          f" of {len(STAGES) - 1}")
    print(f"  sealed prefixes NOT extended (with the cut)   : {moved(cut)}"
          f" of {len(STAGES) - 1}")
    print(f"  re-prefill the cut causes                     : "
          f"{moved(cut) * BLOCK} tokens")
    print("  (Part C arm 1, the retroactive rebuild, for contrast: "
          "4,800 tokens once)")
    print()
    print("  CONTROL -- the byte-movement check is shown a case it MUST "
          "fail, because\n  a check that reads 0 and has never read anything "
          "else measures nothing.\n  Arm 1's own shape: three seals taken as "
          "they were, then the region\n  REBUILT from the rows with the "
          "promises removed, as Part C did it.")
    retro = SessionHistory(SESSION, block=BLOCK, max_blocks=MAX_BLOCKS,
                           layout=LAYOUT_PER_TURN)
    retro.reset(BOUNDARY)
    aligner = PrefixAligner(stub_tokens, block=BLOCK)
    base = base_text()
    before = ""
    for i, upto in enumerate(STAGES):
        if i == 3:
            # the retroactive edit: the region is thrown away and rebuilt
            # without the bare-promise rows, which is what editing an
            # already-sealed history means.
            before = retro._sealed_text
            keep = [r for r in rows
                    if r["id"] <= upto
                    and not (r["role"] == "assistant"
                             and is_bare_promise(r["text"],
                                                 calls.get(str(r["run_id"] or ""))))]
            retro = SessionHistory(SESSION, block=BLOCK, max_blocks=MAX_BLOCKS,
                                   layout=LAYOUT_PER_TURN)
            retro.reset(BOUNDARY)
            retro.append_rows(keep)
            retro.last_row_id = upto
            retro.seal(base, BASE_TOKENS, aligner)
            after = retro._sealed_text
            shared = 0
            for a, b in zip(before, after, strict=False):
                if a != b:
                    break
                shared += 1
            print(f"    sealed bytes before the rebuild               : "
                  f"{len(before)}")
            print(f"    sealed bytes after                            : "
                  f"{len(after)}")
            print(f"    longest common prefix                         : "
                  f"{shared}")
            print(f"    extended rather than rewritten                : "
                  f"{after.startswith(before)}   <-- the failure the check "
                  f"exists to catch")
            print(f"    bytes of sealed region invalidated            : "
                  f"{len(before) - shared}")
            break
        retro.append_rows([r for r in rows
                           if retro.last_row_id < r["id"] <= upto])
        retro.last_row_id = upto
        retro.seal(base, BASE_TOKENS, aligner)
    print()

    # ---- 4. what the read costs on the fold path -------------------------
    print("=== 4. the fold-path read, timed on the live store (read-only) ===")
    promise_rows = [r for r in rows
                    if r["role"] == "assistant" and opens_with_promise(r["text"])]
    print(f"  promise turns in this window                  : "
          f"{len(promise_rows)} of {sum(1 for r in rows if r['role'] == 'assistant')}"
          f" assistant rows")
    t0 = time.perf_counter()
    n = 0
    for r in promise_rows:
        lo = r["ts"]
        cur = conn.execute(
            "select ts, json from ledger where source='gateway' and ts>=? "
            "order by id asc limit 512",
            (lo[:19] + ".000Z",))
        for ts, js in cur:
            n += 1
            if ts > r["ts"]:
                break
            rec = json.loads(js)
            if rec.get("event") == "tool_loop" and rec.get("run_id") == r["run_id"]:
                break
    dt = (time.perf_counter() - t0) * 1000
    print(f"  bounded scans run                             : {len(promise_rows)}")
    print(f"  ledger rows examined, total                   : {n}")
    print(f"  wall                                          : {dt:.1f} ms "
          f"({dt / max(len(promise_rows), 1):.1f} ms per promise turn)")
    print(f"  turns that pay NOTHING (text test only)       : "
          f"{sum(1 for r in rows if r['role'] == 'assistant') - len(promise_rows)}")

    assert uncut_region.promises_cut == 0
    print(f"\n  region.promises_cut: uncut {uncut_region.promises_cut}, "
          f"cut {cut_region.promises_cut}")


if __name__ == "__main__":
    main()
