#!/usr/bin/env python3
"""Task 13 Part E: ten harness turns, and what the history costs each one.

WHAT THIS PROVES, and how to read it. The session history lives in the stable
prefix, append-only, above the last block boundary
(`brain/src/brain/context/history.py`). A prefix cache is a prefix cache, so
turn N+1's prompt agrees with turn N's up to the point turn N's transcript
stopped, and `cached_tokens` is::

    1,568 x floor( (prefix + header + history as of the previous turn) / 1,568 )

which HOLDS while the appended text stays inside one block and STEPS UP BY
EXACTLY 1,568 the turn after it crosses one. The table below is that: the
`cached` column is flat, then a step of one block, then flat again. A step
that is not a multiple of 1,568 is a defect and the script says so.

It also records what the region itself reports (`/health.history`: turns,
tokens, blocks, reseeds), so the step in `cached` can be lined up against the
turn whose text crossed the boundary and against the reseal that followed it.

THE TEN TURNS ARE NOT INDEPENDENT. Six of them cannot be answered without the
turns before them -- "what did I just ask you", "and the second one?", "what is
my name?" (the name is given in turn 1 and never repeated), and the two
summaries at the end. The transcript this writes is the other half of the
proof: before this slice the prompt carried no conversation history at all
(`tests/golden/test_compaction.py`), so every one of those six would have been
answered blind.

    uv run python bench/13/history/measure.py \\
        | tee bench/13/history/00-ten-turns.txt

    uv run python bench/13/history/measure.py --turns 20 --json out.json

WHAT IT TOUCHES. One websocket to the brain's `/robot` on a session id that is
NOT the robot's (`--session`, default `history-probe`), exactly as
`bench/11/partF/one_turn.py` does: the Pi is registered on session `reachy` and
never sees these frames, so nothing is spoken and the robot is not moved. The
store is opened READ-ONLY for the `runs` rows. `/health` is a GET. Nothing
here writes anything.

A probe session starts with an empty history, which is the point: the region
is built from `turns` rows scoped to `state.day_boundary.boundary_seq`, and a
session nobody has spoken to has none.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sqlite3
import time
import urllib.request

import websockets

ENV_FILE = "~/.config/hexapod/brain.env"
STORE = "~/.local/share/hexapod/hexapod.db"
HEALTH = "http://127.0.0.1:18792/health"
BLOCK = 1568  # gx10-1's engine block; the script re-reads it from /health

#: The ten turns. Turns 3, 4, 6, 7, 9 and 10 cannot be answered without an
#: earlier one, which is more than the three the brief asks for. Each asks for
#: a few sentences rather than a word, so ten exchanges are enough transcript
#: to cross a 1,568-token block at least once (about 150-250 tokens an
#: exchange); `--turns` repeats the tail of the list to go further.
TURNS: tuple[str, ...] = (
    # 1: introduces a name that is never repeated. Turn 7 needs it.
    "Good evening. My name is Ryan, and I am going to ask you ten things in a "
    "row. Please answer each one in two or three sentences.",
    # 2: a substantive answer, so the transcript grows.
    "What is the difference between a hexapod's tripod gait and its wave gait?",
    # 3: DEPENDS ON TURN 2. With no history this is unanswerable.
    "What did I just ask you?",
    # 4: DEPENDS ON TURN 2.
    "Now tell me about the ripple gait, and say how it differs from the one "
    "you just described.",
    # 5: three numbered things, so turn 6 has something to point at.
    "I have three questions about the kitchen: is the light on, is the kettle "
    "hot, and is the window open?",
    # 6: DEPENDS ON TURN 5. The classic follow-up.
    "And the second one?",
    # 7: DEPENDS ON TURN 1, eleven turns of transcript earlier.
    "What is my name?",
    # 8: filler with substance, to move the transcript along.
    "Describe, in three sentences, what you would do if your camera went blind "
    "in the middle of a conversation.",
    # 9: DEPENDS ON EVERY TURN SO FAR.
    "Summarise everything I have asked you so far, one short line each.",
    # 10: DEPENDS ON EVERY TURN SO FAR, and on what you could not answer.
    "Which of my questions have you not actually been able to answer, and why?",
)


def token(env_file: str) -> str:
    """`BRAIN_TOKEN` from the env file. Never printed (bench/11/partF)."""
    path = pathlib.Path(env_file).expanduser()
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("BRAIN_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def health(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310
            return json.loads(response.read())
    except Exception as exc:  # noqa: BLE001 - a health miss is a blank column
        return {"error": f"{type(exc).__name__}: {exc}"}


def runs_row(store: str, run_id: str) -> dict:
    db = sqlite3.connect(f"file:{pathlib.Path(store).expanduser()}?mode=ro", uri=True)
    try:
        row = db.execute(
            "select state, prompt_tokens, cached_tokens, completion_tokens, ttft_ms, total_ms "
            "from runs where run_id=? and state in ('FINAL','SILENT','ABORTED','ERROR') "
            "order by id desc limit 1", (run_id,)).fetchone()
    finally:
        db.close()
    if not row:
        return {}
    state, prompt, cached, completion, ttft, total = row
    return {"state": state, "prompt_tokens": prompt, "cached_tokens": cached,
            "completion_tokens": completion, "ttft_ms": ttft, "total_ms": total,
            "uncached": None if prompt is None or cached is None else prompt - cached}


async def one_turn(url: str, text: str, timeout: float) -> tuple[str | None, str]:
    """One `chat.send`, to the terminal frame. Returns `(run_id, reply)`."""
    run_id, out = None, []
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "chat.send", "text": text,
                                  "client_msg_id": f"hist-{int(time.time() * 1000)}"}))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = await asyncio.wait_for(ws.recv(), timeout=deadline - time.monotonic())
            if isinstance(raw, bytes):
                continue
            frame = json.loads(raw)
            kind = frame.get("type")
            if kind == "user_message_ack":
                run_id = frame.get("run_id")
            elif kind == "assistant_delta":
                out.append(frame.get("text") or "")
            elif kind == "run_state":
                if frame.get("state") in ("pending", "streaming"):
                    continue
                run_id = run_id or frame.get("run_id")
                break
    return run_id, "".join(out)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="history-probe",
                    help="NOT the robot's session; nothing is spoken")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--health", default=HEALTH)
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--turns", type=int, default=len(TURNS),
                    help="how many turns to send; over ten repeats the tail")
    ap.add_argument("--settle", type=float, default=1.5,
                    help="seconds between turns, so a reseal's re-warm lands first")
    ap.add_argument("--json", default="", help="also write the rows here")
    a = ap.parse_args()

    tok = token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    shown = f"{a.url}?session={a.session}" + ("&token=<masked>" if tok else "")

    print("# bench/13/history/measure.py -- task 13 Part E")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"connect {shown}")

    start = health(a.health)
    block = int(((start.get("prefix_block") or {}).get("tokens")) or BLOCK)
    print(f"prefix_block: {block} (source "
          f"{((start.get('prefix_block') or {}).get('source'))})")
    print(f"prefix_tokens at start: {start.get('prefix_tokens')}")
    print(f"history at start: {json.dumps(start.get('history'), sort_keys=True)}")
    print()

    texts = [TURNS[i] if i < len(TURNS) else TURNS[len(TURNS) - 1 - (i % 4)]
             for i in range(max(1, a.turns))]
    rows: list[dict] = []
    for index, text in enumerate(texts, start=1):
        t0 = time.monotonic()
        run_id, reply = await one_turn(url, text, a.timeout)
        elapsed = time.monotonic() - t0
        after = health(a.health)
        hist = after.get("history") or {}
        row = {
            "n": index, "run_id": run_id, "text": text, "reply": reply,
            "wall_s": round(elapsed, 3),
            "history_turns": hist.get("turns"), "history_tokens": hist.get("tokens"),
            "history_blocks": hist.get("blocks"), "reseeds": hist.get("reseeds"),
            "dropped": hist.get("dropped"), "sealed_at": hist.get("sealed_at"),
            "prefix_tokens": after.get("prefix_tokens"),
            **runs_row(a.store, run_id or ""),
        }
        rows.append(row)
        print(f"--- turn {index}: {text}")
        print(f"    reply: {reply[:400]!r}")
        print(f"    run {run_id} prompt={row.get('prompt_tokens')} "
              f"cached={row.get('cached_tokens')} uncached={row.get('uncached')} "
              f"ttft_ms={row.get('ttft_ms')}")
        print(f"    history: turns={row['history_turns']} tokens={row['history_tokens']} "
              f"blocks={row['history_blocks']} reseeds={row['reseeds']} "
              f"dropped={row['dropped']}")
        if a.settle:
            await asyncio.sleep(a.settle)

    # -- the table and the step-up check ------------------------------------
    print()
    print("| n | prompt | cached | uncached | Δcached | hist turns | hist tokens "
          "| blocks | reseeds |")
    print("|---|---|---|---|---|---|---|---|---|")
    previous = None
    steps: list[int] = []
    for row in rows:
        cached = row.get("cached_tokens")
        delta = None if previous is None or cached is None else cached - previous
        if delta:
            steps.append(delta)
        previous = cached if cached is not None else previous
        print(f"| {row['n']} | {row.get('prompt_tokens')} | {cached} | "
              f"{row.get('uncached')} | {'' if delta is None else delta} | "
              f"{row['history_turns']} | {row['history_tokens']} | "
              f"{row['history_blocks']} | {row['reseeds']} |")

    print()
    if not steps:
        print(f"NO STEP: `cached_tokens` never moved. The transcript did not cross "
              f"{block} tokens in {len(rows)} turns -- re-run with --turns 20. "
              f"(This is not a failure of the rule; it is a short conversation.)")
    bad = [s for s in steps if s % block != 0]
    print(f"steps in cached_tokens: {steps or '-'}")
    print(f"every step a whole block of {block}: {'YES' if steps and not bad else 'no'}"
          + (f" -- offenders {bad}" if bad else ""))

    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(rows, indent=2, sort_keys=True))
        print(f"rows -> {a.json}")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
