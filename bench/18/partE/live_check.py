#!/usr/bin/env python3
"""Task 18 Part E's live check: 30 harness turns at 15 s, then 90 s of quiet.

WHAT THIS PROVES. The task 14 ruling (`docs/rules/brain-core.md` section 8):
the history fold waits for `BRAIN_HISTORY_FOLD_SILENCE_S` (20 s) of session
silence, and at ceiling + `BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS` (4) it runs
anyway, exempt from the voice abort once past its prefill. The brief asks for
one live check that "a long harness conversation (30 turns at 15 s spacing)
never fights the summariser and that the region is folded within a minute of
the room going quiet". So:

    PASS = (no summary call was attempted during the 30 turns, or no summary
            call was aborted by a turn) AND (a fold landed within 60 s of the
            last turn).

The first clause has an OR in it on purpose. Zero attempts is the ordinary
outcome, because 30 short turns do not reach ceiling + 4 sealed blocks; if the
conversation IS long enough to trip the backstop, the ruling's claim is not
"nothing was attempted" but "nothing was aborted", and that is what is checked
instead. Both are "the conversation never fights the summariser".

WHAT IT TOUCHES. One websocket to the brain's `/robot` on a probe session that
is NOT the robot's (`--session`, default `fold-probe`), exactly as
`bench/13/history/measure.py` does: the Pi is registered on session `reachy`
and never sees these frames, so **the robot does not speak and is not moved**.
`/health` is a GET, polled every 5 s. The store is opened READ-ONLY, for the
`model_gateway` ledger rows the summary calls write. Nothing here writes
anything, restarts anything, or kills anything.

    bash bench/18/partE/live_check.sh

    # or, directly:
    uv run python bench/18/partE/live_check.py \
        --turns 30 --spacing 15 --quiet 90 \
        | tee bench/18/partE/00-live-check.txt

READ IT AS. Three tables: the turn table (one row per turn, with the region's
blocks and the fold counters as of that turn), the poll table (the 5 s
`/health.history` samples through the whole window, so the deferrals climbing
and the fold landing are both visible against the clock), and the verdict.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import pathlib
import sqlite3
import time
import urllib.request

import websockets

ENV_FILE = "~/.config/hexapod/brain.env"
STORE = "~/.local/share/hexapod/hexapod.db"
HEALTH = "http://127.0.0.1:18792/health"

#: Thirty turns of ordinary conversation. They are deliberately SHORT: the
#: check is about when the fold runs, not about how much transcript one turn
#: makes, and a 30-turn region of short exchanges is the case the ruling
#: describes (over the ceiling, nowhere near the backstop).
TURNS: tuple[str, ...] = (
    "Good evening. I am going to ask you thirty short things in a row; "
    "please keep each answer to a sentence or two.",
    "What is the difference between a tripod gait and a wave gait?",
    "What did I just ask you?",
    "How many legs are you standing on right now?",
    "Is the kitchen light on?",
    "And the kettle?",
    "What is your favourite thing about this room?",
    "Tell me one thing you noticed today.",
    "What time do you think it is?",
    "Do you remember the first thing I asked you tonight?",
    "What would you do if your camera went dark?",
    "Say something short about the weather.",
    "What is the slowest gait you know?",
    "And the fastest?",
    "Which one do you use most?",
    "Are you warm?",
    "What is the quietest part of your day?",
    "Name one thing you would like to be better at.",
    "What did I ask you two questions ago?",
    "Is there anything you want to ask me?",
    "How long have we been talking?",
    "What is the last thing you said?",
    "Tell me something you have not said tonight.",
    "Do you prefer questions or instructions?",
    "What is the smallest thing you can see?",
    "Count to five for me.",
    "What is one thing about this conversation you would summarise?",
    "If you had to forget half of tonight, which half?",
    "What is my name?",
    "That is thirty. Thank you -- I am going to be quiet now.",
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
    except Exception as exc:  # noqa: BLE001 - a health miss is a blank row
        return {"error": f"{type(exc).__name__}: {exc}"}


def region_of(body: dict, session: str) -> dict:
    """THIS session's region out of `/health.history` (defect D-E5, task 13).

    `/health.history` reports `BRAIN_SESSION_ID`'s region as the top-level
    body and every other session under `others`, so a script that reads the
    top level describes the ROBOT's region and not the probe's.
    """
    hist = body.get("history") or {}
    if hist.get("session") == session:
        return hist
    for other in hist.get("others") or ():
        if other.get("session") == session:
            return other
    return {}


def sample(body: dict, session: str) -> dict:
    """One poll row: the fold's whole state, plus the gateway's registry."""
    region = region_of(body, session)
    ambient = body.get("ambient") or {}
    in_flight = [c for c in (ambient.get("in_flight") or ())
                 if c.get("consumer") == "history_summary"]
    return {
        "t": time.time(),
        "turns": region.get("turns"),
        "blocks": region.get("blocks"),
        "max_blocks": region.get("max_blocks"),
        "backstop_blocks": region.get("backstop_blocks"),
        "at_ceiling": region.get("at_ceiling"),
        "at_backstop": region.get("at_backstop"),
        "silent_for_s": region.get("silent_for_s"),
        "summaries": region.get("summaries"),
        "summarised": region.get("summarised"),
        "deferred_silence": region.get("deferred_silence"),
        "summary_deferred": region.get("summary_deferred"),
        "backstop_folds": region.get("backstop_folds"),
        "summary_failures": region.get("summary_failures"),
        "summary_in_flight": region.get("summary_in_flight"),
        "summary_at": region.get("summary_at"),
        "in_flight": len(in_flight),
        "in_flight_age_s": (in_flight[0].get("age_s") if in_flight else None),
        "exempt": (in_flight[0].get("exempt") if in_flight else None),
        "aborts": (ambient.get("aborts") or {}).get("history_summary", 0),
        "exempted": (ambient.get("exempted") or {}).get("history_summary", 0),
    }


def iso19(at: float) -> str:
    """`2026-09-07T04:07:00`: the ledger's own stamp, cut to whole seconds.

    `ModelGateway` writes `datetime.now(UTC).isoformat(timespec=\"milliseconds\")`,
    which ends `.123+00:00`, and `time.strftime` would end `Z`. Comparing the
    two as strings gets the same second wrong ('.' sorts below 'Z'), so every
    comparison here is made on the first nineteen characters of both.
    """
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at))


def summary_calls(store: str, since_iso: str) -> list[dict]:
    """The `model_gateway` ledger rows this window's summary calls wrote.

    `ledger.json` is double-encoded for `model_gateway`'s rows, which is why
    the query matches on the bare consumer tag rather than on a JSON path.
    """
    path = pathlib.Path(store).expanduser()
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = db.execute(
            "select ts, json from ledger where writer='model_gateway' "
            "and json like '%history_summary%' and substr(ts, 1, 19) >= ? order by id",
            (since_iso[:19],)).fetchall()
    finally:
        db.close()
    out = []
    for ts, raw in rows:
        try:
            payload = json.loads(raw)
            if isinstance(payload, str):
                payload = json.loads(payload)
        except Exception:  # noqa: BLE001 - a row that will not parse is a blank
            continue
        out.append({
            "ts": ts,
            "method": payload.get("method"),
            "ttft_ms": payload.get("ttft_ms"),
            "total_ms": payload.get("total_ms"),
            "prompt_tokens": payload.get("prompt_tokens"),
            "completion_tokens": payload.get("completion_tokens"),
            "finish_reason": payload.get("finish_reason"),
            "error": payload.get("error"),
        })
    return out


async def one_turn(url: str, text: str, timeout: float) -> tuple[str | None, str, float]:
    """One `chat.send`, to the terminal frame. `(run_id, reply, wall_s)`."""
    run_id, out = None, []
    t0 = time.monotonic()
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "chat.send", "text": text,
                                  "client_msg_id": f"fold-{int(time.time() * 1000)}"}))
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
    return run_id, "".join(out), time.monotonic() - t0


async def poller(url: str, session: str, every: float, rows: list[dict],
                 stop: asyncio.Event) -> None:
    """`/health` every `every` seconds, for the whole window."""
    while not stop.is_set():
        rows.append(sample(health(url), session))
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=every)


def table(rows: list[dict], columns: list[tuple[str, str]]) -> str:
    head = "| " + " | ".join(label for label, _ in columns) + " |"
    rule = "|" + "|".join("---" for _ in columns) + "|"
    body = []
    for row in rows:
        body.append("| " + " | ".join(
            "" if row.get(key) is None else str(row.get(key)) for _, key in columns) + " |")
    return "\n".join([head, rule, *body])


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="fold-probe",
                    help="NOT the robot's session; nothing is spoken")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--health", default=HEALTH)
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--turns", type=int, default=30)
    ap.add_argument("--spacing", type=float, default=15.0,
                    help="seconds between the START of one turn and the next")
    ap.add_argument("--quiet", type=float, default=90.0,
                    help="seconds of silence after the last turn")
    ap.add_argument("--poll", type=float, default=5.0)
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--fold-within", type=float, default=60.0,
                    help="the pass window: a fold within this long of the last turn")
    ap.add_argument("--json", default="", help="also write every row here")
    a = ap.parse_args()

    tok = token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    shown = f"{a.url}?session={a.session}" + ("&token=<masked>" if tok else "")

    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print("# bench/18/partE/live_check.py -- task 18 Part E, the deferred fold")
    print(f"$ date -u -> {started}")
    print(f"connect {shown}")
    print(f"plan: {a.turns} turns at {a.spacing:.0f} s, then {a.quiet:.0f} s of quiet; "
          f"/health every {a.poll:.0f} s")

    start = health(a.health)
    region0 = region_of(start, a.session)
    print(f"\nprefix_block: {((start.get('prefix_block') or {}).get('tokens'))}")
    print(f"history layout: {(start.get('history') or {}).get('layout')}  "
          f"max_blocks: {(start.get('history') or {}).get('max_blocks')}")
    print(f"knobs as the brain read them: fold_silence_s="
          f"{region0.get('fold_silence_s')} fold_backstop_blocks="
          f"{region0.get('fold_backstop_blocks')} "
          f"(a blank pair means this session has no region yet; the poll table "
          f"below carries them from the first turn on)")
    print(f"history at start ({a.session}): {json.dumps(region0, sort_keys=True)}")
    aborts0 = ((start.get("ambient") or {}).get("aborts") or {}).get("history_summary", 0)
    exempt0 = ((start.get("ambient") or {}).get("exempted") or {}).get("history_summary", 0)

    polls: list[dict] = []
    stop = asyncio.Event()
    poll_task = asyncio.create_task(poller(a.health, a.session, a.poll, polls, stop))

    texts = [TURNS[i % len(TURNS)] for i in range(max(1, a.turns))]
    turns: list[dict] = []
    t_first = time.time()
    try:
        for index, text in enumerate(texts, start=1):
            due = time.monotonic()
            run_id, reply, wall = await one_turn(url, text, a.timeout)
            after = sample(health(a.health), a.session)
            row = {"n": index, "run_id": run_id, "wall_s": round(wall, 2),
                   "text": text[:48], "reply": reply[:64].replace("\n", " "),
                   **{k: after.get(k) for k in
                      ("turns", "blocks", "at_ceiling", "at_backstop", "summaries",
                       "deferred_silence", "summary_deferred", "backstop_folds",
                       "summary_failures", "in_flight", "aborts", "exempted")}}
            turns.append(row)
            print(f"--- turn {index}/{len(texts)} {row['wall_s']}s "
                  f"blocks={row['blocks']} summaries={row['summaries']} "
                  f"deferred_silence={row['deferred_silence']} "
                  f"aborts={row['aborts']}  {reply[:70]!r}")
            left = a.spacing - (time.monotonic() - due)
            if index < len(texts) and left > 0:
                await asyncio.sleep(left)
        t_last = time.time()
        print(f"\n--- last turn at {time.strftime('%H:%M:%SZ', time.gmtime(t_last))}; "
              f"{a.quiet:.0f} s of quiet begins")
        await asyncio.sleep(a.quiet)
    finally:
        stop.set()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(poll_task, timeout=10)

    end = health(a.health)
    final = sample(end, a.session)
    calls = summary_calls(a.store, iso19(t_first))

    # ---- the tables -----------------------------------------------------
    print("\n## turns\n")
    print(table(turns, [("n", "n"), ("wall s", "wall_s"), ("region turns", "turns"),
                        ("blocks", "blocks"), ("ceiling", "at_ceiling"),
                        ("backstop", "at_backstop"), ("summaries", "summaries"),
                        ("deferred (silence)", "deferred_silence"),
                        ("deferred (speech)", "summary_deferred"),
                        ("backstop folds", "backstop_folds"),
                        ("failures", "summary_failures"),
                        ("in flight", "in_flight"), ("aborts", "aborts"),
                        ("exempted", "exempted")]))

    print("\n## /health.history every "
          f"{a.poll:.0f} s (t is seconds from the first turn)\n")
    for row in polls:
        row["dt"] = round(row["t"] - t_first, 1)
    print(table(polls, [("t s", "dt"), ("turns", "turns"), ("blocks", "blocks"),
                        ("silent for s", "silent_for_s"), ("ceiling", "at_ceiling"),
                        ("backstop", "at_backstop"), ("summaries", "summaries"),
                        ("deferred (silence)", "deferred_silence"),
                        ("deferred (speech)", "summary_deferred"),
                        ("in flight", "in_flight"), ("call age s", "in_flight_age_s"),
                        ("exempt", "exempt"), ("aborts", "aborts"),
                        ("exempted", "exempted"), ("failures", "summary_failures")]))

    print("\n## the summary calls this window made (model_gateway ledger rows)\n")
    if calls:
        print(table(calls, [("ts", "ts"), ("method", "method"), ("ttft ms", "ttft_ms"),
                            ("total ms", "total_ms"), ("prompt", "prompt_tokens"),
                            ("completion", "completion_tokens"),
                            ("finish", "finish_reason"), ("error", "error")]))
    else:
        print("(none)")

    # ---- the verdict ----------------------------------------------------
    last_iso = iso19(t_last)
    attempts_during = sum(1 for c in calls if str(c["ts"])[:19] <= last_iso)
    aborts = (final.get("aborts") or 0) - aborts0
    exempted = (final.get("exempted") or 0) - exempt0
    folded_at = final.get("summary_at")
    fold_after_last = None if not folded_at else folded_at - t_last
    folds = (final.get("summaries") or 0) - (region0.get("summaries") or 0)

    no_fight = attempts_during == 0 or aborts == 0
    folded_in_time = bool(folds > 0 and fold_after_last is not None
                          and 0 <= fold_after_last <= a.fold_within)
    verdict = "PASS" if (no_fight and folded_in_time) else "FAIL"

    print("\n## verdict\n")
    print(table([
        {"k": "turns sent", "v": len(turns), "want": a.turns},
        {"k": "summary calls attempted during the turns", "v": attempts_during,
         "want": "0, or 0 aborted"},
        {"k": "summary calls aborted by a turn", "v": aborts, "want": 0},
        {"k": "summary calls exempted past their prefill", "v": exempted,
         "want": "0 below the backstop"},
        {"k": "folds deferred for silence", "v": final.get("deferred_silence"),
         "want": "> 0 once at the ceiling"},
        {"k": "folds deferred for speech (the yield rule)",
         "v": final.get("summary_deferred"), "want": "any"},
        {"k": "backstop folds", "v": final.get("backstop_folds"),
         "want": "0 at 30 short turns"},
        {"k": "summary failures", "v": final.get("summary_failures"), "want": 0},
        {"k": "folds landed", "v": folds, "want": "1 or more"},
        {"k": "seconds from the last turn to the fold",
         "v": None if fold_after_last is None else round(fold_after_last, 1),
         "want": f"0 .. {a.fold_within:.0f}"},
        {"k": "blocks at the end", "v": final.get("blocks"),
         "want": f"<= {final.get('max_blocks')}"},
    ], [("check", "k"), ("measured", "v"), ("wanted", "want")]))
    print(f"\n**{verdict}** -- never fought the summariser: {no_fight}; "
          f"folded within {a.fold_within:.0f} s of the room going quiet: "
          f"{folded_in_time}")
    print(f"\nfinal /health.history ({a.session}): "
          f"{json.dumps(region_of(end, a.session), sort_keys=True)}")

    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(
            {"started": started, "args": vars(a), "turns": turns, "polls": polls,
             "calls": calls, "region_before": region0,
             "region_after": region_of(end, a.session), "verdict": verdict}, indent=2))
        print(f"\nrows -> {a.json}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
