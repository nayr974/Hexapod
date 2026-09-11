#!/usr/bin/env python3
"""bench/30/gx10-1/stand_in_speaker.py -- a stand-in for the Pi's speaker.

WHAT IT IS FOR. Task 29 Part B needs a *model reply, spoken*, on a session the
Pi does not speak. Driving a `/robot` turn on `bench19-speak` produces the
reply and **nothing speaks it**: no voice socket is open on that session, so
the session has no `SpeechProgress` hook, so `TurnEngine._stream` sends the run
down the continuous path (`brain/src/brain/turn/engine.py:1179-1185`,
"A session with no `SpeechProgress` attached has no speaker to pace against"),
so `_stream_first_clause_hold` is never entered, `cut_at_first_clause` is never
called, and **no `decode_pacing` row is written at all** -- which is what the
17:21-17:28Z attempts recorded. With nothing speaking there is no `tts_trace`
row and the turn's `speech_outcome` stays null either way.

This process is the missing consumer. It is NOT a new protocol: it plays the
same role the Pi plays on `reachy`, with the same frames, so the gateway runs
its whole speech path -- clause cutting, `first_clause_hold`, TTS requests to
the configured engine, the PCM stream, and the `tts_trace` / `turn_marks`
ledger rows.

THE HANDSHAKE, and where every part of it was read.

  * `ws://127.0.0.1:18800/v1/realtime?session=<id>&drive=0`, token in an
    `Authorization: Bearer` header. Contract 1 ("Auth carrier") and
    `gateway_voice/server.py:_authorized`: the header is checked first and the
    `?token=` query form is what uvicorn writes into the log, so the header is
    the only carrier used here. There is no hello frame and no version
    negotiation -- contract 1, quoted in `VoiceSession.start`: "The first
    thing either side sends is payload".
  * `drive=0` (`server.py:_query_flag`) so this socket never turns anything it
    receives into a `chat.send`. It is a speaker, not a driver.
  * the attach is one frame and one frame only:

        {"type":"tts","driven":true}

    voice contract v1.1 section 10.1 and 10.3, and
    `gateway_voice/session.py:VoiceSession.on_tts` -> `attach_driven` (the
    "attached as driven speech" log line, `session.py:834`). `text`, `flush`
    and `instructions` are ignored on a driven request; the gateway takes the
    text from the run.
  * the reply comes back as one `audio.start`, the PCM of the WHOLE reply in
    binary frames (PCM16LE, 20 ms), then one `audio.end` -- one pair per
    *reply*, not per clause (contract 10.3). `audio.cancelled` replaces the
    end on a barge-in or an aborted run (10.4).
  * **one driven socket speaks exactly one reply.** `attach_driven` returns
    early once `_driven_done` is set (`session.py:803`), which is exactly what
    the Pi does: it opens a socket per reply (contract 2.3 / 10.2). So this
    process rotates its speaker socket after every terminal, and holds a
    second, silent ANCHOR socket open the whole time so the session's
    `RunObserver` and its `SpeechProgress` never go down in the gap between
    two speakers (`gateway_voice/driven.py:RunObservers.release` drops the
    observer at zero refs, and `_stream` re-reads the hook per run).

WHAT IT DOES NOT DO. It does not play the audio, and it does not need to: the
gateway's path is identical whether the far end has a speaker or a counter.
The PCM is counted and discarded. It submits no turns, writes nothing to the
store, starts nothing and stops nothing.

`--session reachy` IS REFUSED, hard, with an error and a non-zero exit. That
is the robot's live session: a driven socket on it would attach to Ryan's own
conversation and would become the speaker for his next reply, taking the PCM
that belongs to the robot's head (`RunObserver.claim`, "last speaker wins").
Thirteen benchmark turns went into that conversation on 2026-09-11 through a
driver whose default session was `reachy`; this refusal is the standing rule
made mechanical, not a warning that can be clicked through.

    # attach and stay up (Ctrl-C or SIGTERM to stop)
    uv run python bench/30/gx10-1/stand_in_speaker.py

    # speak one reply, print the totals and exit
    uv run python bench/30/gx10-1/stand_in_speaker.py --replies 1

    # refused
    uv run python bench/30/gx10-1/stand_in_speaker.py --session reachy
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import importlib.util
import json
import os
import pathlib
import signal
import sys
import urllib.parse
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]

#: The driver's own voice session, `bench/19/partB/speak_trace.py`'s constant.
#: Deliberately NOT `reachy` -- see the docstring.
DEFAULT_SESSION = "bench19-speak"
#: The session this tool refuses to touch, whatever else is asked of it.
FORBIDDEN_SESSION = "reachy"

DEFAULT_URL = "ws://127.0.0.1:18800/v1/realtime"
DEFAULT_ENV_FILE = "~/.config/hexapod/brain.env"

#: The attach frame, contract 10.1. Exactly this, nothing else on it.
DRIVEN_ATTACH = {"type": "tts", "driven": True}

#: `_recv`'s "nothing arrived in --idle-s", distinct from a `None` stop.
_IDLE = object()


def now() -> str:
    """The real clock, UTC, to the millisecond. Every line this tool prints
    carries one so a long step can be told from a stall."""
    return (
        datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def say(message: str) -> None:
    print(f"{now()}  {message}", flush=True)


def load_speak_trace():
    """`read_token` as the other instruments read it, from its own module.

    `bench/19/partB/speak_trace.py` owns the env-file parse and the rule that
    the value goes into a Bearer header and is never printed, never put in a
    URL and never written to a file. It is imported rather than restated so
    there is one copy of that rule.
    """
    path = REPO / "bench" / "19" / "partB" / "speak_trace.py"
    spec = importlib.util.spec_from_file_location("bench19_speak_trace", path)
    if spec is None or spec.loader is None:  # pragma: no cover - path is fixed
        raise SystemExit(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Totals:
    """What the exit line reports. Bytes, chunks and replies, and nothing that
    needed a count to be believed: each reply prints its own row as it ends."""

    def __init__(self) -> None:
        self.replies_started = 0
        self.replies_ended = 0
        self.chunks = 0
        self.bytes = 0
        self.sockets = 0
        self.errors: list[str] = []
        self.sample_rate: int | None = None

    def audio_seconds(self) -> float:
        rate = self.sample_rate or 24000
        return round(self.bytes / (2.0 * rate), 3)


class StandInSpeaker:
    """One anchor socket, and one driven speaker socket per reply."""

    def __init__(self, args, headers: dict[str, str]) -> None:
        self.args = args
        self.headers = headers
        self.totals = Totals()
        self.stopping = asyncio.Event()
        self._session_q = urllib.parse.quote(args.session)

    # ------------------------------------------------------------ the URLs

    def anchor_url(self) -> str:
        # `speak=0` as well as `drive=0`: this socket must never become a
        # second speaker beside the driven one (`server.py`, task 10's flag).
        return f"{self.args.url}?session={self._session_q}&drive=0&speak=0"

    def speaker_url(self) -> str:
        return f"{self.args.url}?session={self._session_q}&drive=0"

    # --------------------------------------------------------- the sockets

    async def run(self) -> int:
        from websockets.asyncio.client import connect  # noqa: PLC0415

        say(
            f"connecting  url={self.args.url}  session={self.args.session}  "
            f"auth={'Bearer header' if self.headers else 'none (no token configured)'}"
        )
        anchor = None
        try:
            anchor = await connect(
                self.anchor_url(), additional_headers=self.headers, max_size=None
            )
        except Exception as exc:  # noqa: BLE001
            say(f"FAILED to open the anchor socket: {type(exc).__name__}: {exc}")
            return 2
        self.totals.sockets += 1
        say(
            "anchor socket open (drive=0, speak=0) -- it holds the session's "
            "RunObserver and its SpeechProgress up between speakers"
        )
        drain = asyncio.create_task(self._drain_anchor(anchor), name="anchor:drain")
        try:
            await self._speaker_loop(connect)
        finally:
            drain.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await drain
            with contextlib.suppress(Exception):
                await anchor.close()
            say("anchor socket closed")
        return 0

    async def _drain_anchor(self, ws) -> None:
        """Read and discard. The anchor sends nothing and expects nothing; a
        reader is here so a frame the gateway does send is not left unread."""
        with contextlib.suppress(Exception):
            async for message in ws:
                if not isinstance(message, bytes | bytearray):
                    say(f"anchor: unexpected frame {message[:200]}")

    async def _speaker_loop(self, connect) -> None:
        while not self.stopping.is_set():
            if self.args.replies and self.totals.replies_ended >= self.args.replies:
                say(f"--replies {self.args.replies} reached")
                return
            try:
                await self._one_speaker(connect)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self.totals.errors.append(f"{type(exc).__name__}: {exc}")
                say(f"speaker socket failed: {type(exc).__name__}: {exc}")
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self.stopping.wait(), self.args.retry_s)
            else:
                # A fresh socket at once: the Pi opens one per reply, and the
                # gap between two of them is text nobody is holding.
                await asyncio.sleep(0)

    async def _one_speaker(self, connect) -> None:
        """Attach as driven speech, speak one reply, close. Contract 10.2."""
        async with connect(
            self.speaker_url(), additional_headers=self.headers, max_size=None
        ) as ws:
            self.totals.sockets += 1
            await ws.send(json.dumps(DRIVEN_ATTACH))
            say(
                f"attached as driven speech on session {self.args.session} "
                f"(sent {json.dumps(DRIVEN_ATTACH)}) -- waiting for the session's "
                "current or next run"
            )
            await self._read_one_reply(ws)

    async def _recv(self, ws):
        """One frame, or `None` for "stop" and `_IDLE` for "nothing yet".

        The stop event is raced against the receive rather than polled around
        it, so SIGTERM is answered at once and not up to `--idle-s` later.
        """
        recv = asyncio.ensure_future(ws.recv())
        stop = asyncio.ensure_future(self.stopping.wait())
        try:
            done, _pending = await asyncio.wait(
                {recv, stop}, timeout=self.args.idle_s, return_when=asyncio.FIRST_COMPLETED
            )
            if recv in done:
                return recv.result()
            if stop in done:
                return None
            return _IDLE
        finally:
            for task in (recv, stop):
                if not task.done():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await task

    async def _read_one_reply(self, ws) -> None:
        reply_bytes = 0
        reply_chunks = 0
        started: float | None = None
        while True:
            message = await self._recv(ws)
            if message is None:
                say("stopping: closing the speaker socket")
                return
            if message is _IDLE:
                say(
                    f"idle {self.args.idle_s:.0f}s: attached, no reply yet "
                    f"(totals so far: {self.totals.replies_ended} replies, "
                    f"{self.totals.bytes} bytes)"
                )
                continue
            if isinstance(message, bytes | bytearray):
                reply_bytes += len(message)
                reply_chunks += 1
                self.totals.bytes += len(message)
                self.totals.chunks += 1
                continue  # counted and discarded: this process plays nothing
            try:
                frame = json.loads(message)
            except ValueError:
                say(f"non-JSON text frame ignored: {message[:200]}")
                continue
            kind = frame.get("type")
            if kind == "audio.start":
                started = asyncio.get_running_loop().time()
                self.totals.replies_started += 1
                self.totals.sample_rate = frame.get("sample_rate") or self.totals.sample_rate
                say(
                    f"reply {self.totals.replies_started} begins: audio.start "
                    f"sample_rate={frame.get('sample_rate')} format={frame.get('format')}"
                )
            elif kind in ("audio.end", "audio.cancelled"):
                self.totals.replies_ended += 1
                elapsed = (
                    None
                    if started is None
                    else round(asyncio.get_running_loop().time() - started, 3)
                )
                rate = self.totals.sample_rate or 24000
                say(
                    f"reply {self.totals.replies_ended} ends: {kind}  "
                    f"{reply_chunks} chunks, {reply_bytes} bytes "
                    f"({reply_bytes / (2.0 * rate):.3f} s of audio at {rate} Hz)"
                    + (f" in {elapsed}s of wall" if elapsed is not None else "")
                )
                return
            elif kind == "error":
                self.totals.errors.append(json.dumps(frame))
                say(f"gateway error frame: {json.dumps(frame)}")
                # `tts_unavailable` is sticky on the socket (ambiguity 8), so
                # this socket is finished either way; the loop opens a new one.
                return
            else:
                say(f"frame: {json.dumps(frame)[:300]}")

    def report(self) -> None:
        t = self.totals
        say(
            f"EXIT totals: replies_started={t.replies_started} "
            f"replies_ended={t.replies_ended} chunks={t.chunks} bytes={t.bytes} "
            f"audio_s={t.audio_seconds()} sockets_opened={t.sockets} "
            f"errors={len(t.errors)}"
        )
        for error in t.errors:
            say(f"  error: {error}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--session",
        default=DEFAULT_SESSION,
        help=f"the voice session to speak for (default {DEFAULT_SESSION}; `reachy` is refused)",
    )
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    parser.add_argument(
        "--replies",
        type=int,
        default=0,
        help="exit after this many replies have ended (0: stay up until stopped)",
    )
    parser.add_argument(
        "--idle-s",
        type=float,
        default=15.0,
        help="seconds between the attached-and-waiting heartbeat lines",
    )
    parser.add_argument(
        "--retry-s", type=float, default=2.0, help="pause before re-opening a failed socket"
    )
    return parser


def guard_session(session: str) -> None:
    """The hard refusal. `reachy` is Ryan's live conversation (see docstring)."""
    if session.strip().lower() == FORBIDDEN_SESSION:
        raise SystemExit(
            "refusing to run: --session reachy is the robot's LIVE session. A driven "
            "socket on it becomes the speaker for Ryan's next reply and takes the PCM "
            "that belongs to the robot's head. Use bench19-speak, or any other "
            "non-reachy session."
        )


async def main_async(args) -> int:
    speak_trace = load_speak_trace()
    env_file = pathlib.Path(args.env_file).expanduser()
    token = speak_trace.read_token(env_file)  # value never printed or stored
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    speaker = StandInSpeaker(args, headers)
    loop = asyncio.get_running_loop()

    def stop(signame: str) -> None:
        say(f"{signame}: stopping")
        speaker.stopping.set()

    for signame in ("SIGTERM", "SIGINT"):
        with contextlib.suppress(NotImplementedError, AttributeError):
            loop.add_signal_handler(
                getattr(signal, signame), stop, signame
            )

    say(f"bench/30/gx10-1/stand_in_speaker.py  pid {os.getpid()}")
    try:
        code = await speaker.run()
    finally:
        speaker.report()
    return code


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    guard_session(args.session)
    try:
        return asyncio.run(main_async(args))
    except KeyboardInterrupt:  # pragma: no cover - the terminal's own stop
        return 0


if __name__ == "__main__":
    sys.exit(main())
