"""A stub /v1/realtime that behaves like the C2 gateway with drive=1.

Enough of the contract for bench/10/mic_feed.py to be exercised end to end with
no brain, no STT, no TTS and no Pi: token check, PCM16 up-path, an energy VAD
with the same 0.35 s hold, partial/final/turn_end, a driven-style reply spoken
back as audio.start + PCM + audio.end, and the two `turn_marks` ledger rows the
real gateway writes (built with the brain's own `build_turn_marks_row`).
"""

import asyncio
import audioop
import json
import pathlib
import sqlite3
import sys
import time

from websockets.asyncio.server import serve

from brain.gateway_voice.marks import build_turn_marks_row

DB = pathlib.Path(sys.argv[1])
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 18899
TOKEN = sys.argv[3] if len(sys.argv) > 3 else ""

RATE = 16000
HOLD_S = 0.35
MIN_TURN_S = 0.45
counter = {"n": 0}


def db_init():
    if DB.exists():
        DB.unlink()
    conn = sqlite3.connect(DB)
    conn.execute(
        "CREATE TABLE ledger (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, "
        "writer TEXT NOT NULL, source TEXT NOT NULL, json TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()


def write_row(row):
    conn = sqlite3.connect(DB, timeout=5)
    conn.execute(
        "insert into ledger(ts,writer,source,json) values(?,?,?,?)",
        (row["anchor_ts"], "brain.gateway_voice", "gateway", json.dumps(row)),
    )
    conn.commit()
    conn.close()


async def send(ws, payload):
    """A closed socket must not stop the rows being written (--close-at-final)."""
    try:
        await ws.send(payload)
    except Exception:
        pass


async def reply(ws, marks, run_id, text):
    """The gateway's speech half: clause -> audio.start -> PCM -> audio.end."""
    await asyncio.sleep(0.25)
    marks["first_delta"] = time.monotonic()
    await asyncio.sleep(0.60)
    marks["first_clause"] = time.monotonic()
    await asyncio.sleep(0.90)
    marks["first_audio"] = time.monotonic()
    await send(ws, json.dumps({"type": "audio.start", "sample_rate": 24000, "format": "pcm16"}))
    frame = b"\x00\x00" * (24000 * 20 // 1000)
    sent = 0
    for _ in range(40):
        await send(ws, frame)
        sent += len(frame)
        await asyncio.sleep(0.02)
    await send(ws, json.dumps({"type": "audio.end"}))
    marks["last_audio"] = time.monotonic()
    now_m, now_w = time.monotonic(), time.time()
    write_row(build_turn_marks_row(
        marks, session_id="reachy", socket_id="stub0001", run_id=run_id,
        client_msg_id="stubmsg", reason="audio_end", drive=True, driven=False,
        transcript=text, pcm_bytes=sent, now_monotonic=now_m, now_wall=now_w))
    # and the "Pi's" driven socket, a beat later and a beat slower
    await asyncio.sleep(0.4)
    attach = marks["first_delta"] + 0.05
    write_row(build_turn_marks_row(
        {"attach": attach, "first_delta": attach + 0.01,
         "first_clause": marks["first_clause"] + 0.05,
         "first_audio": marks["first_audio"] + 0.15,
         "last_audio": marks["last_audio"] + 0.10},
        session_id="reachy", socket_id="stub0002", run_id=run_id,
        client_msg_id=None, reason="closed", drive=False, driven=True,
        transcript="", pcm_bytes=sent, now_monotonic=time.monotonic(),
        now_wall=time.time()))


async def handler(ws):
    header = ws.request.headers.get("authorization") or ""
    if TOKEN and header != f"Bearer {TOKEN}":
        await ws.close(code=4401)
        return
    print("stub: socket open", ws.request.path, flush=True)
    voiced_s = 0.0
    silence_s = 0.0
    marks = {}
    async for message in ws:
        if not isinstance(message, (bytes, bytearray)):
            continue
        seconds = len(message) / 2.0 / RATE
        loud = audioop.rms(bytes(message), 2) > 200
        if loud:
            voiced_s += seconds
            silence_s = 0.0
            continue
        if voiced_s <= 0:
            continue
        silence_s += seconds
        if silence_s < HOLD_S:
            continue
        if voiced_s < MIN_TURN_S:
            voiced_s = silence_s = 0.0
            continue
        marks = {"speech_end": time.monotonic() - silence_s,
                 "first_partial": time.monotonic() - voiced_s}
        counter["n"] += 1
        run_id = f"rstub{counter['n']:08d}"
        text = f"stub transcript {counter['n']}"
        await ws.send(json.dumps({"type": "partial", "text": text[:10]}))
        marks["commit"] = time.monotonic()
        await ws.send(json.dumps({"type": "partial", "text": text}))
        marks["final"] = time.monotonic()
        await ws.send(json.dumps({"type": "final", "text": text}))
        await ws.send(json.dumps({"type": "turn_end"}))
        marks["submit"] = time.monotonic()
        asyncio.get_running_loop().create_task(reply(ws, dict(marks), run_id, text))
        voiced_s = silence_s = 0.0
    print("stub: socket closed", flush=True)


async def main():
    db_init()
    async with serve(handler, "127.0.0.1", PORT):
        print(f"stub: listening on {PORT}", flush=True)
        await asyncio.Future()


asyncio.run(main())
