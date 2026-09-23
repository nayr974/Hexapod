#!/usr/bin/env python3
"""D.4: one synthetic lookup on a bench session, read from its row.

WHY THIS ROUTE. The turn goes in over the head link (`/robot`, the body
protocol) on a session the Pi does not speak, and NO stand-in speaker is
attached. bench/30/gx10-1/stand_in_speaker.py's header records the mechanism:
with no voice socket open on the session there is no `SpeechProgress`, so
`TurnEngine._stream` takes the continuous path and the gateway never enters
the speech path at all. Nothing is synthesised, so this is clear of gx10-2's
TTS bench window either way. The `tool_loop` row is written by the turn engine
regardless of the speech path, which is the row D.4 needs.

THE SESSION IS SET EXPLICITLY, ALWAYS. `body/server.py:350` reads
`?session=<id>` and defaults to `"reachy"` -- Ryan's own conversation -- when
it is absent. An omitted parameter here would put a bench turn into his
history. It is built from a timestamp so it can never collide with a real one.

THE TOKEN IS NEVER PRINTED. `BRAIN_TOKEN` is parsed out of brain.env by a
line reader that does not execute the file (CLAUDE.md: "read by a parser that
does not execute (python, or systemd loading the file itself) and moved by
writing, not printing"). It is never echoed, logged, or put in a URL -- it
rides the Authorization header, which is the carrier the Pi uses and the one
that cannot reach a log.
"""
import asyncio, json, sqlite3, sys, time, datetime
import websockets

ENV = "/home/ryan/.config/hexapod/brain.env"
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
QUESTION = "Look up who currently holds the record for the men's marathon, and tell me the time."

def token() -> str:
    with open(ENV, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("BRAIN_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("BRAIN_TOKEN not found in brain.env")

def gate(db):
    """The three clauses. A zero under a failed clause 3 is an outage."""
    rows = list(db.execute("""SELECT state, count(*) FROM (
        SELECT run_id, state, ROW_NUMBER() OVER (PARTITION BY run_id ORDER BY id DESC) rn
        FROM runs WHERE ts >= datetime('now','-900 seconds')) WHERE rn=1 GROUP BY state"""))
    nonterm = [(s, n) for s, n in rows if s not in ("FINAL", "ERROR", "ABORTED", "CANCELLED")]
    ctl = list(db.execute("SELECT count(*) FROM runs"))[0][0]
    errs = list(db.execute("""SELECT count(*) FROM ledger WHERE ts >= '2026-09-23T01:53:05Z'
        AND (json LIKE '%TierUnavailable%' OR json LIKE '%connect error%')"""))[0][0]
    print(f"  gate 1 latest-state-per-run_id: {rows}  non-terminal={nonterm or 'NONE'}  (control {ctl} runs)")
    print(f"  gate 2 engine-side ERROR since serve: {errs}")
    return not nonterm and errs == 0

async def main():
    sid = "bench-73-d4-" + datetime.datetime.now(datetime.timezone.utc).strftime("%H%M%S")
    db = sqlite3.connect(DB, uri=True)
    if not gate(db):
        raise SystemExit("gate shut -- not sending")
    url = f"ws://127.0.0.1:18792/robot?session={sid}"
    print(f"  session: {sid}   (explicit; the default would be 'reachy')")
    t0 = time.time()
    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {token()}"}) as ws:
        await ws.send(json.dumps({"type": "chat.send", "text": QUESTION}))
        print(f"  sent at {datetime.datetime.now(datetime.timezone.utc):%H:%M:%S}Z, waiting for the run to finish")
        deadline = time.time() + 180
        while time.time() < deadline:
            try:
                frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            except asyncio.TimeoutError:
                continue
            if frame.get("type") in ("chat.final", "chat.error", "run.final"):
                break
    await asyncio.sleep(3.0)
    print(f"  run wall: {time.time()-t0:.1f}s")
    for ev in ("tool_loop", "decode_pacing"):
        for (j,) in db.execute("""SELECT json FROM ledger WHERE json_extract(json,'$.event')=?
              AND json_extract(json,'$.session_id')=? ORDER BY id DESC LIMIT 1""", (ev, sid)):
            d = json.loads(j)
            keep = {k: v for k, v in d.items() if k in (
                "event", "run_id", "tools_offered", "iterations", "calls", "ms",
                "tool_deltas_seen", "tool_deltas_dropped", "request1_finish_reason",
                "requests", "abort_used", "completion_tokens", "prompt_tokens", "cached_tokens")}
            print(f"  {json.dumps(keep)}")
    for (j,) in db.execute("""SELECT json FROM ledger WHERE json_extract(json,'$.event')='turn_request'
          AND json_extract(json,'$.session_id')=? ORDER BY id DESC LIMIT 1""", (sid,)):
        d = json.loads(j)
        print(f"  turn_request: request_index={d.get('request_index')} tool_count={d.get('tool_count')} "
              f"thinking={d.get('thinking')} directive_chars={d.get('directive_chars')} "
              f"directive={d.get('directive')!r} body_sha={str(d.get('body_sha'))[:16]}")
    for (t, r) in db.execute("SELECT text, role FROM turns WHERE session_id=? ORDER BY id", (sid,)):
        print(f"  [{r}] {str(t)[:160]}")

asyncio.run(main())
