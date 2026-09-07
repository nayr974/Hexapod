#!/usr/bin/env python3
"""Task 21 B.2: drive one reply to each of `cancelled`, `cut` and `silent`.

`bench/10/partC/driven_smoke.py` in shape: a **play-only driven socket** on
`/v1/realtime` (`{"type":"tts","driven":true}` -- contract v1.1's attachment,
which is what the Pi's per-reply speaker is) plus a `/robot` socket that sends
one `chat.send` and reads the run to its terminal. What this adds is WHEN the
interrupt goes out.

WHY `tts_cancel` AND NOT A SILERO ONSET. `session.py:536` gates the barge-in on
`event.kind == "speech_start" and self.config.barge_in and self._speaking`, and
`self._speaking` is set at line 814 -- inside `_start_audio`, i.e. on
`audio.start`. So an onset DURING THE FIRST-CLAUSE HOLD, before any audio, can
never reach `_barge_in`: there is nothing yet to barge into. The interrupt the
Pi actually sends is contract 4.3's `tts_cancel` frame on the speaking socket
(`on_json` -> `_cancel_tts(notify=True)`), which is the same `_cancel_tts` the
barge-in path calls, with the same `_note_audio(False, reason)` and therefore
the same `RECORDER.note_audio` write. `driven_smoke.py` already calls it "the
Pi's barge-in clobber". Modes:

  cancelled  tts_cancel the moment `audio.start` arrives and BEFORE any PCM
             frame -- "was any of it heard" is no, so `classify` gives
             `cancelled` (task 20 A.1 tested exactly this case).
  hold       tts_cancel `--hold-at` seconds after the run is acked, without
             waiting for `audio.start` -- the interrupt inside the first-clause
             hold. Nothing was heard, so this is `cancelled` too.
  cut        tts_cancel `--cut-after` seconds after the FIRST PCM frame, so at
             least one clause has been credited through
             `SpeechProgress.note_spoken` -- `spoken_chars > 0` makes it `cut`.
  late-cut   the driven socket is opened only AFTER the run's terminal frame,
             so the reply's `turns` row already exists when the interrupt goes
             out; then `--cut-after` seconds after the first PCM frame.
  late-cancel same, but the cancel goes out at `audio.start` before any PCM.
             These two exist because `cancelled`/`hold`/`cut` above showed that
             an early interrupt is written before `_persist_assistant_turn` has
             written the row, and `_turn_for` then finds nothing to mark.
  silent     no driven socket at all: one ordinary voice socket so the session
             has its `RunObserver`, and a reply that runs to its terminal with
             no speaker attached. `driven.RunObserver.on_frame`'s terminal
             branch calls `RECORDER.note_run_end`, and a `final` terminal that
             never opened audio is `silent`.

Nothing is restarted, no unit is touched, the store is only read (`mode=ro`)
and the token is read in process from the env file and never printed.

    uv run python bench/21/partB/20-bargein.py --mode cut --session t21b2
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import pathlib
import sqlite3
import sys
import time
import uuid

import websockets

ENV = pathlib.Path.home() / ".config/hexapod/brain.env"
STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
VOICE = "ws://127.0.0.1:18800/v1/realtime"
ROBOT = "ws://127.0.0.1:18792/robot"


def token(*keys: str) -> str:
    """The first of `keys` present in the env file. Read, used, never printed.

    `/v1/realtime` checks `BRAIN_VOICE_TOKEN` and `/robot` checks `BRAIN_TOKEN`;
    they are different values and a socket sent the wrong one is closed 4401.
    """
    for key in keys:
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


async def speaker(url: str, headers: dict, out: dict, ready: asyncio.Event,
                  done: asyncio.Event) -> None:
    """The play-only driven socket, and the interrupt."""
    async with websockets.connect(url, additional_headers=headers, max_size=None) as ws:
        out["attached_at"] = time.monotonic()
        await ws.send(json.dumps({"type": "tts", "driven": True}))
        out["driven_sent"] = time.monotonic()
        pcm = 0
        cancelled = False

        async def cancel(why: str) -> None:
            nonlocal cancelled
            if cancelled:
                return
            cancelled = True
            await ws.send(json.dumps({"type": "tts_cancel"}))
            out["cancel_sent"] = time.monotonic()
            out["cancel_why"] = why
            out["pcm_bytes_at_cancel"] = pcm

        ready.set()
        if out["mode"] == "hold":
            async def _hold() -> None:
                await asyncio.sleep(float(out["hold_at"]))
                await cancel("hold: inside the first-clause hold, before audio.start")
            asyncio.get_running_loop().create_task(_hold())

        while True:
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=240.0)
            except TimeoutError:
                out["error"] = "timed out waiting for audio"
                break
            if isinstance(message, bytes):
                if pcm == 0:
                    out["first_pcm"] = time.monotonic()
                    if out["mode"] in ("cut", "late-cut"):
                        await asyncio.sleep(float(out["cut_after"]))
                        await cancel("cut: after the first PCM frame")
                pcm += len(message)
                out["last_pcm"] = time.monotonic()
                continue
            frame = json.loads(message)
            kind = frame.get("type")
            out.setdefault("frames", []).append(kind)
            if kind == "audio.start":
                out.setdefault("audio_start", time.monotonic())
                out["sample_rate"] = frame.get("sample_rate")
                if out["mode"] in ("cancelled", "late-cancel"):
                    await cancel("cancelled: at audio.start, before any PCM")
            elif kind == "audio.end":
                out["audio_end"] = time.monotonic()
                break
            elif kind in ("audio.cancelled", "error"):
                out["terminal"] = frame
                break
        out["pcm_bytes"] = pcm
    done.set()


async def submitter(url: str, headers: dict, prompt: str, out: dict,
                    ready: asyncio.Event) -> None:
    async with websockets.connect(url, additional_headers=headers, max_size=None) as ws:
        await ready.wait()
        cid = uuid.uuid4().hex
        out["submit"] = time.monotonic()
        await ws.send(json.dumps({"type": "chat.send", "client_msg_id": cid,
                                  "text": prompt, "speaker": None,
                                  "speaker_epoch": None}))
        text = ""
        while True:
            frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=300.0))
            kind = frame.get("type")
            if kind == "user_message_ack" and frame.get("client_msg_id") == cid:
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


async def observer_socket(url: str, headers: dict, stop: asyncio.Event) -> None:
    """One plain voice socket, so the session has its RunObserver and nothing
    else. It speaks nothing: `?speak=0`."""
    async with websockets.connect(url, additional_headers=headers, max_size=None) as ws:
        while not stop.is_set():
            try:
                await asyncio.wait_for(ws.recv(), timeout=1.0)
            except TimeoutError:
                continue
            except Exception:  # noqa: BLE001
                break


def turn_row(run_id: str) -> dict | None:
    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    row = con.execute(
        "select id, ts, session_id, role, run_id, speech_outcome, spoken_ms, chunks, "
        "source_proposal_run, text from turns where run_id=? and role='assistant' "
        "order by id desc limit 1", (run_id,)).fetchone()
    con.close()
    return dict(row) if row else None


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True,
                    choices=("cancelled", "hold", "cut", "silent",
                             "late-cut", "late-cancel"))
    ap.add_argument("--session", default="t21b2")
    ap.add_argument("--prompt", default="In two or three sentences, tell me what you "
                                        "did this morning and why it mattered.")
    ap.add_argument("--cut-after", type=float, default=2.5)
    ap.add_argument("--hold-at", type=float, default=1.0,
                    help="seconds after the driven attach to cancel, mode=hold")
    ap.add_argument("--settle", type=float, default=0.4)
    ap.add_argument("--row-wait", type=float, default=8.0)
    ap.add_argument("--after-terminal-s", type=float, default=1.0,
                    help="late-* modes: pause after the run terminal before "
                         "attaching the driven socket")
    args = ap.parse_args()

    vtok = token("BRAIN_VOICE_TOKEN")
    rtok = token("BRAIN_TOKEN")
    headers = {"Authorization": f"Bearer {vtok}"} if vtok else {}
    rheaders = {"Authorization": f"Bearer {rtok}"} if rtok else {}
    del vtok, rtok
    query = f"?session={args.session}"
    voice_url = VOICE + query
    robot_url = ROBOT + query

    t_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"# task 21 B.2 mode={args.mode} session={args.session} {t_iso}")
    print(f"# {voice_url}  (voice auth: {'Bearer header' if headers else 'none'}; "
          f"robot auth: {'Bearer header' if rheaders else 'none'})")
    print(f"# prompt: {args.prompt!r}")

    speak: dict = {"mode": args.mode, "cut_after": args.cut_after,
                   "hold_at": args.hold_at}
    submit: dict = {}
    ready = asyncio.Event()
    done = asyncio.Event()

    if args.mode == "silent":
        stop = asyncio.Event()
        obs = asyncio.create_task(observer_socket(voice_url + "&drive=0&speak=0",
                                                  headers, stop))
        await asyncio.sleep(args.settle)
        ready.set()
        sub = asyncio.create_task(submitter(robot_url, rheaders, args.prompt, submit,
                                            ready))
        await asyncio.wait_for(sub, timeout=300.0)
        await asyncio.sleep(2.0)
        stop.set()
        await asyncio.wait_for(obs, timeout=10.0)
    elif args.mode in ("late-cut", "late-cancel"):
        # submit with no speaker; attach only once the run's terminal -- and so
        # `_persist_assistant_turn`'s row -- has landed.
        stop = asyncio.Event()
        obs = asyncio.create_task(observer_socket(voice_url + "&drive=0&speak=0",
                                                  headers, stop))
        await asyncio.sleep(args.settle)
        ready.set()
        sub = asyncio.create_task(submitter(robot_url, rheaders, args.prompt, submit,
                                            ready))
        await asyncio.wait_for(sub, timeout=300.0)
        # the row is written as the run is persisted; give it a beat, and say so
        await asyncio.sleep(args.after_terminal_s)
        row = turn_row(submit.get("run_id") or "")
        print(f"# run terminal seen; assistant row present before the attach: "
              f"{bool(row)} (id {row.get('id') if row else None})")
        ready2 = asyncio.Event()
        sp = asyncio.create_task(speaker(voice_url, headers, speak, ready2, done))
        try:
            await asyncio.wait_for(done.wait(), timeout=180.0)
        except TimeoutError:
            speak["error"] = "the driven socket never terminated"
        sp.cancel()
        stop.set()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(obs, timeout=10.0)
    else:
        sp = asyncio.create_task(speaker(voice_url, headers, speak, ready, done))
        sub = asyncio.create_task(submitter(robot_url, rheaders, args.prompt, submit,
                                            ready))
        await asyncio.wait_for(sub, timeout=300.0)
        try:
            await asyncio.wait_for(done.wait(), timeout=120.0)
        except TimeoutError:
            speak["error"] = "the driven socket never terminated"
        sp.cancel()

    t0 = submit.get("submit")

    def ms(name, table):
        v = table.get(name)
        return "     -" if (v is None or t0 is None) else f"{(v - t0) * 1000.0:6.0f}"

    print()
    print(f"run_id        : {submit.get('run_id')}  terminal={submit.get('terminal_state')}")
    print(f"reply         : {submit.get('reply', '')!r}")
    print("ms from chat.send")
    for name, table in (("ack", submit), ("first_delta", submit),
                        ("audio_start", speak), ("first_pcm", speak),
                        ("cancel_sent", speak), ("last_pcm", speak),
                        ("run_end", submit), ("audio_end", speak)):
        print(f"  {name:<16}{ms(name, table)}")
    print(f"cancel why    : {speak.get('cancel_why', '-')}")
    print(f"pcm bytes     : {speak.get('pcm_bytes', 0)} "
          f"(at cancel: {speak.get('pcm_bytes_at_cancel', '-')})")
    print(f"driven frames : {speak.get('frames')}")
    print(f"terminal frame: {speak.get('terminal')}")
    if speak.get("error"):
        print(f"speaker error : {speak['error']}")

    run_id = submit.get("run_id")
    row = None
    if run_id:
        deadline = time.monotonic() + args.row_wait
        while time.monotonic() < deadline:
            row = turn_row(run_id)
            if row and row.get("speech_outcome") is not None:
                break
            await asyncio.sleep(0.5)
    print()
    print("## the turn row (store mode=ro)")
    print(json.dumps(row, indent=1, sort_keys=True, default=str) if row else "  no row")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
