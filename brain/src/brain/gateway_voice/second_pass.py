"""The second-pass transcriber: a stronger model re-reads the committed turn.

TASK 108. Ryan, 2026-09-25: "Let's build and enable the second-pass
transcriber."

**Why there is one.** The streaming recogniser damages proper names, and
results 103 Part B found no setting that reaches the shape: vocabulary biasing
is accepted by the server and inert at every boost on every route, no f16 GGUF
exists, and right context 2 makes the split case WORSE by turning a silently
dropped tail into a hallucinated word. Re-reading the committed audio with
Parakeet TDT 0.6b v3 is the only lever with evidence: on a name broken by a
pause it returns "Waldo" where streaming returns "Wald", in 14 ms.

**What it costs, measured before this was written** (results 103 stage 1(a),
at gx10-1's own distribution of Ryan's turn lengths, n=3,104):

    p50 (32 chars)   17 ms warm     p99 (575 chars)  97 ms warm
    p95 (187 chars)  37 ms warm     max (789 chars) 116 ms warm / 180 ms cold

`DEADLINE_MS = 250` is above the cold maximum, so a turn that misses it has
gone wrong rather than merely been long.

**Everything here fails open.** A timeout, a connection error, a bad status, a
malformed body and an empty transcript all return the streaming text. The
second pass is an improvement on a path that must keep working without it,
which is also why its unit carries no `Requires=` and why the flag defaults
off.

**No text is ever logged or put on a row.** The marks row carries the source,
the latency, both char counts and whether they differ -- never either string.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

log = logging.getLogger(__name__)

#: Above the measured cold max of 180 ms (results 103 stage 1(a)).
DEADLINE_MS = 250.0

#: `stt_source` values. A reader can count them without parsing prose.
SOURCE_STREAMING = "streaming"
SOURCE_SECOND_PASS = "second_pass"
SOURCE_TIMEOUT = "second_pass_timeout"
SOURCE_ERROR = "second_pass_error"

#: PCM16 mono 16 kHz, as contract 2.1 has the body send it.
SAMPLE_RATE = 16000
_BYTES_PER_S = 2 * SAMPLE_RATE

#: The buffer's ceiling. Ryan's longest recorded turn is 788 chars, which
#: rendered to 35.3 s of audio; 60 s is a 1.7x margin at 1.92 MB. A cap and
#: not a promise: a socket that never commits must not grow without bound, and
#: dropping the OLDEST is right because the tail of an utterance is the part a
#: late commit is about.
MAX_BUFFER_S = 60.0
MAX_BUFFER_BYTES = int(MAX_BUFFER_S * _BYTES_PER_S)


class UtteranceBuffer:
    """The committed utterance's audio, bounded, oldest dropped first.

    The gateway did not keep this before: `MicIngest` counts bytes and
    `SttSessionClock` counts what reached the engine socket, but nothing held
    the samples, because until now nothing needed to re-read them.
    """

    __slots__ = ("_chunks", "_bytes", "truncated")

    def __init__(self) -> None:
        self._chunks: list[bytes] = []
        self._bytes = 0
        #: True when the cap dropped audio from this utterance, so a reader
        #: knows the second pass saw less than the streaming model did.
        self.truncated = False

    def add(self, pcm: bytes) -> None:
        if not pcm:
            return
        self._chunks.append(pcm)
        self._bytes += len(pcm)
        while self._bytes > MAX_BUFFER_BYTES and self._chunks:
            self.truncated = True
            self._bytes -= len(self._chunks.pop(0))

    def take(self) -> bytes:
        """The utterance, and the buffer is reset for the next one."""
        pcm = b"".join(self._chunks)
        self._chunks, self._bytes = [], 0
        return pcm

    def reset(self) -> None:
        self._chunks, self._bytes = [], 0
        self.truncated = False

    @property
    def seconds(self) -> float:
        return self._bytes / _BYTES_PER_S


@dataclass(frozen=True)
class SecondPassResult:
    """What the gateway acts on, and what the row records."""

    source: str
    text: str
    latency_ms: float | None
    streaming_chars: int
    second_pass_chars: int | None
    differs: bool | None
    #: The HTTP status when the engine answered with one, else `None`. A 401
    #: is a WRONG KEY and must be diagnosable from the row: an auth failure
    #: that reads only as "error" sends an operator to tune a deadline that
    #: was never the problem. The status is not a secret; the key is, and no
    #: key, text or body goes on the row or in the log.
    http_status: int | None = None

    @property
    def used_second_pass(self) -> bool:
        return self.source == SOURCE_SECOND_PASS


def _wav(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    import struct
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) +
            b"data" + struct.pack("<I", len(pcm)) + pcm)


def _post(url: str, pcm: bytes, key: str | None, timeout_s: float) -> str:
    b = "----hexapod-second-pass"
    body = (f"--{b}\r\nContent-Disposition: form-data; "
            f"name=\"model\"\r\n\r\nparakeet-tdt\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode()
    body += _wav(pcm) + b"\r\n" + f"--{b}--\r\n".encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(req, timeout=timeout_s) as r:
        return str(json.loads(r.read().decode()).get("text") or "")


async def transcribe(
    pcm: bytes,
    streaming_text: str,
    *,
    url: str,
    api_key: str | None = None,
    deadline_ms: float = DEADLINE_MS,
    post=_post,
) -> SecondPassResult:
    """Re-read `pcm`; return the text the gateway should act on, and why.

    **Fails open in every branch.** The only way the second pass's text is
    returned is that it arrived inside the deadline and was non-empty.
    """
    n_stream = len(streaming_text or "")
    if not pcm:
        return SecondPassResult(SOURCE_STREAMING, streaming_text, None,
                                n_stream, None, None)
    t0 = time.monotonic()
    budget = max(0.001, float(deadline_ms) / 1000.0)
    try:
        text = await asyncio.wait_for(
            asyncio.to_thread(post, url, pcm, api_key, budget), timeout=budget)
    except TimeoutError:
        # A LATE REPLY IS DISCARDED, NOT CARRIED. `wait_for` cancels the wait;
        # the thread may still finish, and its answer belongs to a turn that
        # has already been acted on. Applying it to the NEXT turn is the fault
        # this tree has hit before (task 44's first-sound stamp, results 95).
        ms = (time.monotonic() - t0) * 1000.0
        log.info("voice: second pass missed its %.0f ms deadline (%.0f ms)",
                 deadline_ms, ms)
        return SecondPassResult(SOURCE_TIMEOUT, streaming_text, round(ms, 1),
                                n_stream, None, None)
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as e:
        ms = (time.monotonic() - t0) * 1000.0
        #: `HTTPError` subclasses `URLError`, so an auth failure already lands
        #: here rather than in the timeout branch -- the status is what was
        #: missing, not the classification.
        status = getattr(e, "code", None)
        log.info("voice: second pass failed (%s%s); keeping the streaming final",
                 type(e).__name__, f" {status}" if status else "")
        return SecondPassResult(SOURCE_ERROR, streaming_text, round(ms, 1),
                                n_stream, None, None,
                                http_status=int(status) if status else None)
    ms = (time.monotonic() - t0) * 1000.0
    if not (text or "").strip():
        #: An empty transcript is not an improvement on a final that has words.
        return SecondPassResult(SOURCE_ERROR, streaming_text, round(ms, 1),
                                n_stream, 0, None)
    return SecondPassResult(
        SOURCE_SECOND_PASS, text, round(ms, 1), n_stream, len(text),
        #: Compared on the normalised strings, so casing and trailing
        #: punctuation do not read as a disagreement about the words.
        (text or "").strip().lower() != (streaming_text or "").strip().lower(),
    )
