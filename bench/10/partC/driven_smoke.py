#!/usr/bin/env python3
"""Task 10 Part C.2 smoke: gateway-driven speech against the real engines.

Two sockets, the deployed topology (voice contract 2.3) with the Pi's half
played by stdlib code:

* `/robot` -- one `chat.send`, the way the Pi submits a turn (body contract
  3.1). This stands in for the robot's own body socket.
* `/v1/realtime` -- one `{"type":"tts","driven":true}` and nothing else, the
  way the play-only Pi asks the gateway to speak the reply (voice contract
  v1.1). Everything after that is read and timed, never answered.

It measures, on one monotonic clock:

    end of submit  -> the ack (the run exists)
                   -> the first assistant_delta
                   -> the first clause the gateway cut  (from the ledger row)
                   -> the first audio frame SENT        (audio.start on the wire)
                   -> audio.end

and prints the `turn_marks` ledger row the gateway wrote for the driven
socket, which is the same instrument Part C.3 and Part D read.

    uv run python bench/10/partC/driven_smoke.py \
        --host 127.0.0.1 --port 8095 --store bench/10/partC/dev.sqlite

Tier A and the TTS container must be up; the brain is a *dev* brain on a free
port, never `brain.service`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import time
import uuid

import websockets

PROMPT = "In one or two sentences, what should I know about the weather today?"


def marks_rows(path: str, limit: int = 4) -> list[dict]:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    rows = [
        json.loads(r["json"])
        for r in db.execute(
            "select json from ledger where source='gateway'"
            " and json_extract(json,'$.event')='turn_marks'"
            " order by id desc limit ?",
            (limit,),
        )
    ]
    db.close()
    return rows


async def speaker(url: str, out: dict, done: asyncio.Event) -> None:
    """The play-only socket: one driven request, then read until audio.end.

    `cancel_after` stands in for the Pi's barge-in clobber: `tts_cancel` on
    this socket that many seconds after the first PCM frame.
    """
    async with websockets.connect(url, max_size=None) as ws:
        out["connected"] = time.monotonic()
        await ws.send(json.dumps({"type": "tts", "driven": True}))
        out["driven_sent"] = time.monotonic()
        out["attached"] = True
        starts = ends = 0
        pcm = 0
        while True:
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=180.0)
            except TimeoutError:
                out["error"] = "timed out waiting for audio"
                break
            if isinstance(message, bytes):
                if pcm == 0:
                    out["first_pcm"] = time.monotonic()
                    if out.get("cancel_after"):
                        await asyncio.sleep(float(out["cancel_after"]))
                        await ws.send(json.dumps({"type": "tts_cancel"}))
                        out["cancel_sent"] = time.monotonic()
                pcm += len(message)
                out["last_pcm"] = time.monotonic()
                continue
            frame = json.loads(message)
            kind = frame.get("type")
            out.setdefault("frames", []).append(kind)
            if kind == "audio.start":
                starts += 1
                out.setdefault("audio_start", time.monotonic())
                out["sample_rate"] = frame.get("sample_rate")
            elif kind == "audio.end":
                ends += 1
                out["audio_end"] = time.monotonic()
                break
            elif kind in ("audio.cancelled", "error"):
                out["terminal"] = frame
                break
        out["starts"], out["ends"], out["pcm_bytes"] = starts, ends, pcm
    done.set()


async def submitter(url: str, out: dict, ready: asyncio.Event) -> None:
    """The Pi's `/robot`: one `chat.send`, then read the run to its terminal."""
    async with websockets.connect(url, max_size=None) as ws:
        await ready.wait()
        client_msg_id = uuid.uuid4().hex
        out["submit"] = time.monotonic()
        await ws.send(
            json.dumps(
                {
                    "type": "chat.send",
                    "client_msg_id": client_msg_id,
                    "text": PROMPT,
                    "speaker": None,
                    "speaker_epoch": None,
                }
            )
        )
        out["submit_done"] = time.monotonic()
        text = ""
        while True:
            frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=180.0))
            kind = frame.get("type")
            if kind == "user_message_ack" and frame.get("client_msg_id") == client_msg_id:
                out["ack"] = time.monotonic()
                out["run_id"] = frame.get("run_id")
            elif kind == "assistant_delta":
                out.setdefault("first_delta", time.monotonic())
                text += frame.get("text") or ""
            elif kind == "run_state":
                out["terminal_state"] = frame.get("state")
                out["run_end"] = time.monotonic()
                break
        out["reply"] = text


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--session", default="reachy")
    ap.add_argument("--token", default="")
    ap.add_argument("--store", default="bench/10/partC/dev.sqlite")
    ap.add_argument("--settle", type=float, default=0.4)
    ap.add_argument("--prompt", default=PROMPT)
    ap.add_argument("--cancel-after", type=float, default=0.0,
                    help="send tts_cancel this many seconds after the first PCM frame")
    args = ap.parse_args()

    base = f"ws://{args.host}:{args.port}"
    query = f"?session={args.session}" + (f"&token={args.token}" if args.token else "")
    voice_url = f"{base}/v1/realtime{query}"
    robot_url = f"{base}/robot{query}"

    globals()["PROMPT"] = args.prompt
    speak: dict = {"cancel_after": args.cancel_after}
    submit: dict = {}
    ready = asyncio.Event()
    done = asyncio.Event()

    speak_task = asyncio.create_task(speaker(voice_url, speak, done))
    submit_task = asyncio.create_task(submitter(robot_url, submit, ready))
    # The driven socket attaches first, exactly as the Pi's does: it opens on
    # the reply's start. The observer would cover a late attach, but the point
    # of the number below is the ordinary case.
    while "driven_sent" not in speak:
        await asyncio.sleep(0.01)
    await asyncio.sleep(args.settle)
    ready.set()
    await asyncio.wait_for(submit_task, timeout=200.0)
    await asyncio.wait_for(speak_task, timeout=200.0)

    t0 = submit.get("submit_done")

    def ms(name: str, table: dict) -> str:
        value = table.get(name)
        if value is None or t0 is None:
            return "     -"
        return f"{(value - t0) * 1000.0:6.0f}"

    print(f"prompt        : {args.prompt}")
    print(f"run_id        : {submit.get('run_id')}  state={submit.get('terminal_state')}")
    print(f"reply         : {submit.get('reply', '')!r}")
    print()
    print("ms from end of submit (chat.send written to the socket)")
    print(f"  ack                 {ms('ack', submit)}")
    print(f"  first_delta         {ms('first_delta', submit)}")
    print(f"  audio.start SENT    {ms('audio_start', speak)}")
    print(f"  first PCM frame     {ms('first_pcm', speak)}")
    print(f"  last PCM frame      {ms('last_pcm', speak)}")
    print(f"  run terminal        {ms('run_end', submit)}")
    print(f"  audio.end           {ms('audio_end', speak)}")
    if speak.get("cancel_sent"):
        print(f"  tts_cancel sent     {ms('cancel_sent', speak)}")
    print()
    print(
        f"audio.start count={speak.get('starts')}  audio.end count={speak.get('ends')}"
        f"  sample_rate={speak.get('sample_rate')}"
    )
    pcm = speak.get("pcm_bytes", 0)
    rate = speak.get("sample_rate") or 24000
    print(f"pcm_bytes={pcm} = {pcm / (2.0 * rate):.2f} s of speech at {rate} Hz")
    if speak.get("terminal"):
        print(f"terminal frame: {speak['terminal']}")
    print()
    print("turn_marks rows (newest first):")
    try:
        for row in marks_rows(args.store):
            print(json.dumps(row, indent=2, sort_keys=True))
    except sqlite3.Error as exc:
        print(f"  store unreadable: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
