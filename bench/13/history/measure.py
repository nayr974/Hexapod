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


def _said_once(reply: str) -> bool:
    """False when the reply contains its own first half a second time.

    Defect D-E2's live signature: the whole reply, verbatim, twice, separated
    by a blank line (`turns` row 420, 2026-09-06). Whitespace-insensitive, and
    it only fires on a doubling of at least 40 characters, so a repeated short
    phrase in a normal answer is not called a defect.
    """
    body = " ".join((reply or "").split())
    if len(body) < 80:
        return True
    half = len(body) // 2
    for size in range(half, 39, -1):
        head = body[:size]
        if head and body.count(head) > 1:
            return False
    return True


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


def region_of(body: dict, session: str) -> dict:
    """THIS session's history region out of `/health.history`. **Defect D-E5.**

    `/health.history` reports `BRAIN_SESSION_ID`'s region as the top-level
    body and every other session under `others`
    (`brain/context/assembly.py:history_health`). The first version of this
    script read the top-level body only, so on 2026-09-06 every history
    column of `00-ten-turns.txt` and `02-twenty-turns.txt` described the
    ROBOT's 220-turn region and not the probe's -- the run's own numbers had
    to be recovered afterwards from `bench/13/live/health_poll.py`
    (`docs/results/13-console-and-golden-tests.md` E.13.2, E.13.11 D-E5).

    Returns `{}` when the probe session has no region yet, which is what the
    first turn of a fresh session looks like and is not an error.
    """
    hist = body.get("history") or {}
    if hist.get("session") == session:
        return hist
    for other in hist.get("others") or ():
        if other.get("session") == session:
            return other
    return {}


def runs_row(store: str, run_id: str) -> dict:
    """The turn's `runs` row, its Tier A requests, and its persisted reply.

    `requests` and `per_request` come from the `model_gateway` ledger rows
    tagged with this run: a turn can make more than one Tier A request (the
    tool loop, and `first_clause_hold`'s continuation), the `runs` row carries
    only the LAST one's counts, and a table that does not say so cannot be
    read (E.13.2, the -1,568 columns). `reply_stored` is the assistant `turns`
    row, so the emitted text can be checked against what was persisted --
    defect D-E2 put the whole reply in both, twice.
    """
    db = sqlite3.connect(f"file:{pathlib.Path(store).expanduser()}?mode=ro", uri=True)
    try:
        row = db.execute(
            "select state, prompt_tokens, cached_tokens, completion_tokens, ttft_ms, total_ms "
            "from runs where run_id=? and state in ('FINAL','SILENT','ABORTED','ERROR') "
            "order by id desc limit 1", (run_id,)).fetchone()
        # `ledger.json` is a JSON *object* for `brain.turn`'s rows and a JSON
        # *string* (double-encoded) for `model_gateway`'s, so the only pattern
        # that finds both is the bare run id.
        calls = db.execute(
            "select json from ledger where writer='model_gateway' and json like ? "
            "order by id", (f"%{run_id}%",)).fetchall()
        said = db.execute(
            "select text from turns where run_id=? and role='assistant' order by id",
            (run_id,)).fetchall()
        echoes = db.execute(
            "select json from ledger where json like ? and json like '%echo_suppressed%' "
            "order by id", (f"%{run_id}%",)).fetchall()
    finally:
        db.close()
    per_request = []
    for (raw,) in calls:
        try:
            payload = json.loads(raw)
            if isinstance(payload, str):
                payload = json.loads(payload)
        except Exception:  # noqa: BLE001 - a row that will not parse is a blank
            continue
        per_request.append({k: payload.get(k) for k in
                            ("prompt_tokens", "cached_tokens", "completion_tokens",
                             "ttft_ms", "finish_reason", "error")})
    out = {
        "requests": len(per_request) or None,
        "per_request": per_request,
        "reply_stored": said[-1][0] if said else None,
        "echo_suppressed": len(echoes),
    }
    if not row:
        return out
    state, prompt, cached, completion, ttft, total = row
    out.update({"state": state, "prompt_tokens": prompt, "cached_tokens": cached,
                "completion_tokens": completion, "ttft_ms": ttft, "total_ms": total,
                "uncached": None if prompt is None or cached is None else prompt - cached})
    return out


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
    # D-E5: THIS session's region, not `BRAIN_SESSION_ID`'s.
    print(f"history at start ({a.session}): "
          f"{json.dumps(region_of(start, a.session), sort_keys=True)}")
    primary = {k: v for k, v in (start.get("history") or {}).items() if k != "others"}
    print(f"history at start (primary): {json.dumps(primary, sort_keys=True)}")
    print(f"prefix_warm at start: {json.dumps(start.get('prefix_warm'), sort_keys=True)}")
    print()

    texts = [TURNS[i] if i < len(TURNS) else TURNS[len(TURNS) - 1 - (i % 4)]
             for i in range(max(1, a.turns))]
    rows: list[dict] = []
    for index, text in enumerate(texts, start=1):
        t0 = time.monotonic()
        run_id, reply = await one_turn(url, text, a.timeout)
        elapsed = time.monotonic() - t0
        after = health(a.health)
        hist = region_of(after, a.session)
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
        # D-E2: the run must have said its reply once. The emitted text (the
        # `assistant_delta` frames, joined) is compared with the persisted
        # assistant `turns` row, and both are checked for a doubled half.
        row["said_once"] = _said_once(reply)
        row["emitted_matches_stored"] = (
            None if row.get("reply_stored") is None
            else reply.strip() == (row["reply_stored"] or "").strip())
        print(f"--- turn {index}: {text}")
        print(f"    reply: {reply[:400]!r}")
        print(f"    run {run_id} prompt={row.get('prompt_tokens')} "
              f"cached={row.get('cached_tokens')} uncached={row.get('uncached')} "
              f"ttft_ms={row.get('ttft_ms')} requests={row.get('requests')}")
        for k, call in enumerate(row.get("per_request") or (), start=1):
            print(f"      request {k}: prompt={call['prompt_tokens']} "
                  f"cached={call['cached_tokens']} completion={call['completion_tokens']} "
                  f"ttft_ms={call['ttft_ms']} finish={call['finish_reason']}"
                  + (f" error={call['error']}" if call.get("error") else ""))
        print(f"    history({a.session}): turns={row['history_turns']} "
              f"tokens={row['history_tokens']} blocks={row['history_blocks']} "
              f"reseeds={row['reseeds']} dropped={row['dropped']}")
        print(f"    said once: {row['said_once']}  emitted==stored: "
              f"{row['emitted_matches_stored']}  echo_suppressed rows: "
              f"{row.get('echo_suppressed')}")
        if a.settle:
            await asyncio.sleep(a.settle)

    # -- the table and the step-up check ------------------------------------
    print()
    print("| n | prompt | cached | uncached | Δcached | requests | ttft_ms "
          "| hist turns | hist tokens | blocks | reseeds |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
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
              f"{row.get('requests')} | {row.get('ttft_ms')} | "
              f"{row['history_turns']} | {row['history_tokens']} | "
              f"{row['history_blocks']} | {row['reseeds']} |")

    # -- the first request of each turn, which is the one the rule is about --
    print()
    print("# every Tier A request, in order. `cached` on a turn's LAST "
          "request is what the table above reports; a two-request turn's "
          "second request re-sends a prompt its own first request has just "
          "prefilled, which is where E.13.2's -1,568 came from.")
    print("| n | # | prompt | cached | uncached | completion | ttft_ms | finish |")
    print("|---|---|---|---|---|---|---|---|")
    for row in rows:
        for k, call in enumerate(row.get("per_request") or (), start=1):
            prompt, cached = call.get("prompt_tokens"), call.get("cached_tokens")
            unc = None if prompt is None or cached is None else prompt - cached
            print(f"| {row['n']} | {k} | {prompt} | {cached} | {unc} | "
                  f"{call.get('completion_tokens')} | {call.get('ttft_ms')} | "
                  f"{call.get('finish_reason')} |")

    # -- D-E2: every reply said once ---------------------------------------
    print()
    doubled = [r["n"] for r in rows if r.get("said_once") is False]
    mismatched = [r["n"] for r in rows if r.get("emitted_matches_stored") is False]
    echoed = [(r["n"], r.get("echo_suppressed")) for r in rows if r.get("echo_suppressed")]
    print(f"turns whose reply is doubled: {doubled or 'none'}")
    print(f"turns whose emitted text differs from the persisted one: "
          f"{mismatched or 'none'}")
    print(f"turns where the engine suppressed a re-say (D-E2's guard): "
          f"{echoed or 'none'}")

    ttfts = sorted(r["ttft_ms"] for r in rows if r.get("ttft_ms") is not None)
    if ttfts:
        mid = len(ttfts) // 2
        p50 = ttfts[mid] if len(ttfts) % 2 else (ttfts[mid - 1] + ttfts[mid]) / 2
        print(f"ttft_ms n={len(ttfts)} p50={p50} min={ttfts[0]} max={ttfts[-1]}")

    print()
    if not steps:
        print(f"NO STEP: `cached_tokens` never moved. The transcript did not cross "
              f"{block} tokens in {len(rows)} turns -- re-run with --turns 20. "
              f"(This is not a failure of the rule; it is a short conversation.)")
    bad = [s for s in steps if s % block != 0]
    print(f"steps in cached_tokens: {steps or '-'}")
    print(f"every step a whole block of {block}: {'YES' if steps and not bad else 'no'}"
          + (f" -- offenders {bad}" if bad else ""))

    end = health(a.health)
    print()
    print(f"history at end ({a.session}): "
          f"{json.dumps(region_of(end, a.session), sort_keys=True)}")
    print(f"/health.history (whole): {json.dumps(end.get('history'), sort_keys=True)}")
    print(f"/health.history_reseed: {json.dumps(end.get('history_reseed'), sort_keys=True)}")

    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(rows, indent=2, sort_keys=True))
        print(f"rows -> {a.json}")
    return 0 if not bad and not doubled and not mismatched else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
