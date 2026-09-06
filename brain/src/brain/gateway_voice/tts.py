"""The TTS adapter: task 06's container, its streaming PCM, and the clause cut.

Decision 17: "TTS is Qwen3-TTS 1.7B on the faster-qwen3-tts runtime ... with
per-request instruction and a 4-frame first chunk". Task 06 Part B measured
it and `deploy/tts-qwen3-vc.service` runs it on `127.0.0.1:8013`, so this
module speaks that server's OpenAI-shaped endpoint:

    POST /v1/audio/speech
    {"model": "tts-1", "input": "...", "voice": "ref_voice",
     "response_format": "pcm", "instruct": "speak happily, warm and bright"}

and reads back one continuous **PCM16LE mono stream at 24 kHz** (the server's
`SAMPLE_RATE`; `bench/06/adapters/qwen3_tts_fq2.py` confirms it from the WAV
header at load). The clone is server-side configuration in
`deploy/tts-qwen3-vc/voices.json`, not a request field, and the seed is
per voice: nothing here sends either.

Three lessons from `bench/06/adapters/qwen3_tts_fq2.py` are carried verbatim
because each one is a bug if it is not:

1. **The odd byte.** `read1()` can split a 2-byte sample across two reads.
   "the harness drops a trailing odd byte, which would shift the rest of the
   utterance by one byte and turn it into full-scale noise. Carry it." The
   carry is in `_stream_one` here too, and the same rule appears on the other
   side of the wire: contract 2.1, the server drops the odd trailing byte of
   an *up-path* frame.
2. **Interleave, i.e. one request at a time.** "a new {tts} must NOT preempt
   the clause still synthesizing (that dropped every clause but the last)"
   (rules 7, "Sequential clause queue"). Clauses go through one queue and one
   worker; only `tts_cancel` drains it.
3. **`instruct` is a per-request natural-language direction**, and the tag
   table that produces it is the brain's one table
   (`brain/context/emotion_tags.py`, plan 6.1). Tags are stripped from the
   spoken text before it is sent: Qwen3-TTS has no inline tag vocabulary and
   "an `[super happy]` left in `input` is read out loud".

Text shaping carried from rules 7: the em-dash rewrite (one pass, merging the
gateway's and the adapter's two copies), the emoji strip, the word-boundary
hold when `flush` is false, the 200 ms sentence pause / 0 ms clause pause
keyed on the *original* trailing mark, 20 ms output frames, and "TTS error
terminates the utterance" -- a failure after `audio.start` sends `error` and
then `audio.end`, so the client's accounting stays balanced and the relay's
`speaking` flag is never stuck.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import re
from typing import Any, Protocol, runtime_checkable

from .protocol import TTS_FRAME_MS, TTS_SAMPLE_RATE

log = logging.getLogger(__name__)

__all__ = [
    "CLAUSE_MARKS",
    "FIRST_CLAUSE_MARKS",
    "FIRST_CUT_MAX_CHARS",
    "FIRST_CUT_MIN_WORDS",
    "LATER_CUT_MAX_CHARS",
    "PAUSE_CLAUSE_MS",
    "PAUSE_SENTENCE_MS",
    "SENTENCE_MARKS",
    "ClauseCutter",
    "Qwen3TtsEngine",
    "StubTtsEngine",
    "TtsChunk",
    "TtsEngine",
    "TtsError",
    "shape_text",
]

#: Rules 7 / `streaming_tts.py:95-101`, carried: 200 ms after `. ! ? ...`,
#: 0 ms after `, ; :`, emitted as zero frames after the clause's audio.
PAUSE_SENTENCE_MS = 200
PAUSE_CLAUSE_MS = 0

SENTENCE_MARKS = ".!?…"
CLAUSE_MARKS = ",;:"

#: `clause_chunking.py:14,19,25` through `cortex_client.py:330-373`: the Pi's
#: own clause policy, which the gateway now performs. "cut at `. ! ?` only;
#: force a cut at 70 chars for the first frame or 200 chars thereafter,
#: falling back to comma, then word boundary". 6.1 adds the first-audio rule:
#: "the gateway cuts on the first clause boundary, not the first sentence".
FIRST_CUT_MAX_CHARS = 70
LATER_CUT_MAX_CHARS = 200

#: Task 10 Part C.2 as amended (`docs/tasks/10-...md:84-85`): the gateway cuts
#: "at the first clause boundary (comma, semicolon, colon, dash, or a sentence
#: end; minimum eight words)". The minimum qualifies the *clause* marks only --
#: a sentence end is always a legal place to stop, which is why a short reply
#: ("Sure, I can do that.") takes its first cut at the period rather than
#: waiting for eight words that never come. Without the minimum the cutter
#: handed TTS one word ("Sure,"), which synthesises in ~150 ms and then leaves
#: the speaker dry while the second clause is decoded and synthesised.
FIRST_CUT_MIN_WORDS = 8
#: The first cut's clause marks: `CLAUSE_MARKS` plus the dashes the task names.
#: `shape_text` rewrites a spaced dash to ", " *after* the cut, so the mark is
#: still here when the cutter looks at it.
FIRST_CLAUSE_MARKS = CLAUSE_MARKS + "\u2014\u2013\u2015"

#: Rules 7 / `streaming_tts.py:269`, verbatim.
_END_OK = " \t\n\r.!?,;:—–)]}\"'"

#: Rules 7: em-dash, en-dash and horizontal bar with surrounding spaces become
#: ", " -- "the Qwen3-TTS voice renders '—' as an awkward stretched sound or
#: drops the beat". Unspaced en-dash (numeric ranges) is left alone.
_DASH_RE = re.compile(r"[ \t]*[—―][ \t]*|[ \t]+–[ \t]*|[ \t]*–[ \t]+")

#: Rules 7 / `streaming_tts.py:102-129`: "the model reads these aloud by NAME
#: ('rocket', 'robot face')".
_EMOJI_RE = re.compile(
    "[" 
    "\U0001f000-\U0001faff"
    "\U00002190-\U000021ff"
    "\U00002300-\U000023ff"
    "\U00002600-\U000027bf"
    "\U0000fe0f\U0000200d\U000020e3"
    "]+"
)


class TtsError(RuntimeError):
    """A backend failure. `status` is set only for a non-200 reply."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclasses.dataclass
class TtsChunk:
    """One piece of PCM16LE at `sample_rate`, ready for a binary frame."""

    pcm: bytes
    sample_rate: int = TTS_SAMPLE_RATE


@runtime_checkable
class TtsEngine(Protocol):
    """What the session needs from a speech engine."""

    def stream(self, text: str, instruct: str | None = None) -> Any:
        """An async iterator of `bytes` of PCM16LE at `sample_rate`."""
        ...

    @property
    def sample_rate(self) -> int: ...

    async def aclose(self) -> None: ...


# --------------------------------------------------------------------------
# text shaping
# --------------------------------------------------------------------------


def shape_text(text: str) -> str:
    """The em-dash rewrite and the emoji strip, in one pass (rules 7)."""
    out = _DASH_RE.sub(", ", text or "")
    out = _EMOJI_RE.sub("", out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def pause_ms_for(text: str) -> int:
    """Rules 7: "keyed on the ORIGINAL trailing mark (before em-dash rewrite)"."""
    tail = (text or "").rstrip()
    if not tail:
        return 0
    if tail[-1] in SENTENCE_MARKS:
        return PAUSE_SENTENCE_MS
    if tail[-1] in CLAUSE_MARKS:
        return PAUSE_CLAUSE_MS
    return 0


def safe_release(buffer: str, flush: bool) -> tuple[str, str]:
    """Rules 7's word-boundary hold: (release, hold).

    "never send a clause ending mid-word; hold the trailing partial word until
    whitespace, punctuation, or `flush`" -- "the model voiced the 't' as a
    letter and the word split ('tee, one')".
    """
    if flush or not buffer:
        return buffer, ""
    for i in range(len(buffer) - 1, -1, -1):
        if buffer[i] in _END_OK:
            return buffer[: i + 1], buffer[i + 1 :]
    return "", buffer


class ClauseCutter:
    """Cut a token stream into clauses: the first one short, then sentences.

    `REWRITE-PLAN.md` 6.1: "The reply template opens with a short clause the
    gateway can hand to TTS at once, and the gateway cuts on the first clause
    boundary, not the first sentence." Task 10 Part C.2 adds the floor: the
    first clause mark counts only after `FIRST_CUT_MIN_WORDS` words, and a
    sentence end always counts. After the first, the Pi's own policy applies:
    sentence marks, with a forced cut at `LATER_CUT_MAX_CHARS` falling back to
    a comma and then a word boundary.
    """

    def __init__(
        self,
        *,
        first_max_chars: int = FIRST_CUT_MAX_CHARS,
        later_max_chars: int = LATER_CUT_MAX_CHARS,
        first_min_words: int = FIRST_CUT_MIN_WORDS,
    ) -> None:
        self.first_max_chars = first_max_chars
        self.later_max_chars = later_max_chars
        self.first_min_words = first_min_words
        self.buffer = ""
        self.cuts = 0

    def feed(self, text: str) -> list[str]:
        """Append a delta; return whatever clauses are now complete."""
        self.buffer += text or ""
        out: list[str] = []
        while True:
            clause = self._cut()
            if clause is None:
                return out
            out.append(clause)

    def flush(self) -> list[str]:
        """End of stream: everything left, as one clause."""
        rest, self.buffer = self.buffer.strip(), ""
        if not rest:
            return []
        self.cuts += 1
        return [rest]

    def _cut(self) -> str | None:
        first = self.cuts == 0
        limit = self.first_max_chars if first else self.later_max_chars
        index = (
            self._first_boundary(self.buffer)
            if first
            else self._first_mark(self.buffer, SENTENCE_MARKS)
        )
        if index is None and len(self.buffer) >= limit:
            index = self._forced(self.buffer, limit)
        if index is None:
            return None
        clause, self.buffer = self.buffer[: index + 1].strip(), self.buffer[index + 1 :]
        if not clause:
            return None
        self.cuts += 1
        return clause

    def _first_boundary(self, text: str) -> int | None:
        """The first cut: a sentence end anywhere, a clause mark after eight
        words. `FIRST_CUT_MIN_WORDS` has the reason."""
        for i, ch in enumerate(text):
            if ch not in SENTENCE_MARKS and ch not in FIRST_CLAUSE_MARKS:
                continue
            if i + 1 < len(text) and not text[i + 1].isspace():
                continue  # "1.5", "e.g." -- the same guard as `_first_mark`
            if ch in SENTENCE_MARKS:
                return i
            if len(text[:i].split()) >= self.first_min_words:
                return i
        return None

    @staticmethod
    def _first_mark(text: str, marks: str) -> int | None:
        for i, ch in enumerate(text):
            if ch in marks:
                # "1.5" and "e.g." would cut mid-number/abbreviation; require
                # the mark to be followed by space or end, as the Pi's own
                # sentence step does (`tts_instructions.py:62-87`).
                if i + 1 >= len(text) or text[i + 1].isspace():
                    return i
        return None

    @staticmethod
    def _forced(text: str, limit: int) -> int | None:
        window = text[:limit]
        comma = max(window.rfind(c) for c in CLAUSE_MARKS)
        if comma > 0:
            return comma
        space = window.rfind(" ")
        return space if space > 0 else None


# --------------------------------------------------------------------------
# the engine
# --------------------------------------------------------------------------


class Qwen3TtsEngine:
    """`POST /v1/audio/speech` with `response_format: "pcm"`, streamed.

    One `httpx.AsyncClient` for the process. `stream()` yields PCM bytes and
    is cancellable: cancelling the iterator closes the HTTP response, which
    is what `tts_cancel` needs (contract 4.3, "cancel the clause being
    synthesised").
    """

    def __init__(
        self,
        *,
        url: str = "http://127.0.0.1:8013",
        voice: str = "ref_voice",
        model: str = "tts-1",
        sample_rate: int = TTS_SAMPLE_RATE,
        timeout: float = 300.0,
        connect_timeout: float = 5.0,
    ) -> None:
        self.url = url.rstrip("/")
        self.voice = voice
        self.model = model
        self._sample_rate = sample_rate
        self.timeout = timeout
        self.connect_timeout = connect_timeout
        self._client: Any = None

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    def _http(self):
        if self._client is None:
            import httpx

            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout, connect=self.connect_timeout)
            )
        return self._client

    def body(self, text: str, instruct: str | None) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "input": text,
            "voice": self.voice,
            "response_format": "pcm",
        }
        if instruct:
            body["instruct"] = instruct
        return body

    async def health(self) -> dict[str, Any]:
        """`GET /health`. Raises on anything but a 200, which is what makes
        the lazy open fail loudly enough to become `tts_unavailable`."""
        response = await self._http().get(f"{self.url}/health")
        response.raise_for_status()
        return response.json()

    async def stream(self, text: str, instruct: str | None = None):
        """Yield PCM16LE bytes. Raises `TtsError` on a backend failure."""
        import httpx

        carry = b""
        try:
            async with self._http().stream(
                "POST", f"{self.url}/v1/audio/speech", json=self.body(text, instruct)
            ) as response:
                if response.status_code != 200:
                    detail = (await response.aread())[:2000].decode("utf-8", "replace")
                    raise TtsError(
                        f"TTS backend returned {response.status_code}: {detail}",
                        status=response.status_code,
                    )
                async for chunk in response.aiter_bytes():
                    if not chunk:
                        continue
                    if carry:
                        chunk, carry = carry + chunk, b""
                    if len(chunk) % 2:
                        chunk, carry = chunk[:-1], chunk[-1:]
                    if chunk:
                        yield chunk
        except httpx.HTTPError as exc:
            raise TtsError(f"TTS backend unreachable: {exc}") from exc

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


class StubTtsEngine:
    """A `TtsEngine` that synthesises silence, for the contract tests."""

    def __init__(
        self,
        *,
        sample_rate: int = TTS_SAMPLE_RATE,
        ms_per_char: float = 60.0,
        fail: TtsError | None = None,
        fail_after_first: TtsError | None = None,
        open_fail: Exception | None = None,
        delay_s: float = 0.0,
    ) -> None:
        self._sample_rate = sample_rate
        self.ms_per_char = ms_per_char
        self.fail = fail
        self.fail_after_first = fail_after_first
        self.open_fail = open_fail
        self.delay_s = delay_s
        self.requests: list[tuple[str, str | None]] = []
        self.closed = False

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    async def health(self) -> dict[str, Any]:
        if self.open_fail is not None:
            raise self.open_fail
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append((text, instruct))
        if self.fail is not None:
            raise self.fail
        total = int(self._sample_rate * len(text) * self.ms_per_char / 1000.0)
        frame = max(1, self._sample_rate * TTS_FRAME_MS // 1000)
        sent = 0
        first = True
        while sent < total:
            n = min(frame, total - sent)
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            yield b"\x00\x00" * n
            sent += n
            if first and self.fail_after_first is not None:
                raise self.fail_after_first
            first = False

    async def aclose(self) -> None:
        self.closed = True
