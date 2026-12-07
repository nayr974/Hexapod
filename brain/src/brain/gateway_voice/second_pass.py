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

`DEADLINE_MS` was 250, above the cold maximum, so a turn that missed it had
gone wrong rather than merely been long. It is 400 since planning's word of
2026-12-03 (Ryan's): a second listen answering at 300 ms stands.

**Everything here fails open.** A timeout, a connection error, a bad status, a
malformed body and an empty transcript all return the streaming text. The
second pass is an improvement on a path that must keep working without it,
which is also why its unit carries no `Requires=` and why the flag defaults
off.

**Both texts go on the row (decision 107: rows may carry his words).** The
marks row carries the source, the latency, both char counts, whether they
differ, and since 2026-12-03 `first_text` and `second_text` -- the second
listen's own words even when a rule kept the first listen's. Neither is logged.

**WHICH ENGINE IS A KNOB SINCE TASK 285.** Ryan ruled on 2026-10-25 (decision
112) that Granite Speech 4.1 2b should take this path live, over results
279's recommendation to keep Parakeet. The model name moved out of `_post`'s
multipart body into `MODEL` / `BRAIN_VOICE_SECOND_PASS_MODEL`, the row gained
`second_pass_model` so a census spanning the swap can be split by engine, and
the deadline he set is 1000 ms ("lets up that to a second of latency"), which
`BRAIN_VOICE_SECOND_PASS_DEADLINE_MS` already carried. The defaults here are
unchanged, so a brain that sets neither behaves exactly as it did: the swap
is three lines in gx10-1's `brain.env` and a restart, and reverting those
three lines is the way back.

**THE 400 ms BELOW IS THE DEFAULT, NOT THE LIVE VALUE AFTER THAT SWAP.** With
Granite at 1000 ms the deadline stops being "above the cold maximum" and
becomes a real budget: measured on this box (results 285), fp8 Granite is
466 ms at Ryan's p95 turn length of 187 characters and 908 ms at 627, so a
turn longer than that falls open to the streaming text exactly as a miss does
today. Nothing about the fail-open contract changes; what changes is that
missing becomes a length outcome rather than a fault.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass

from ..turn.readings import bare_words
from .turn_end import VAD_THRESHOLD

log = logging.getLogger(__name__)

#: Above the measured cold max of 180 ms (results 103 stage 1(a)); 250 until
#: planning's word of 2026-12-03 moved it to 400.
DEADLINE_MS = 400.0

#: BRIEF 800: THE DEADLINE WHEN THE FIRST LISTEN WAS LOST -- the streaming
#: socket ended, or its commit failed, after speech was heard. The second
#: listen is then the only reading of his words there will be, so missing
#: `DEADLINE_MS` would close his turn empty for 400 ms of patience (decision
#: 216: his voice turn wins over anything that delays it). 2 s is five times
#: that deadline and eleven times the measured cold max (180 ms); the live
#: lost turn of 03:41:09Z 12-05 was answered in 39 ms.
LOST_DEADLINE_MS = 2000.0

#: THE ENGINE'S MODEL FIELD, AND IT IS NOW A KNOB (task 285). It was the
#: literal `"parakeet-tdt"` inside `_post`, which is the live
#: `stt-second-pass.service`'s short name -- and NOT the server's own catalogue
#: id (`parakeet-tdt-0.6b-v3.oss-align.q8_0`, read from `/v1/models` on
#: 2026-10-24); that engine accepts the short name, and what the gateway sends
#: is what matters here.
#:
#: The DEFAULT IS THE OLD LITERAL, so a brain that does not set
#: `BRAIN_VOICE_SECOND_PASS_MODEL` sends exactly the bytes it sent before this
#: change. Ryan ruled on 2026-10-25 (decision 112) that Granite Speech 4.1 2b
#: should take this path live; the swap is three lines in gx10-1's
#: `brain.env` and a restart, not a landing, which is why the knob exists
#: rather than a second literal.
MODEL = "parakeet-tdt"

#: BRIEF 883, DECISION 376 (Ryan, 2026-12-07: "ok let's do the swap"): THE
#: SECOND LISTEN IS COHERE TRANSCRIBE 2.0. 881 measured it right 31 to 2
#: against Parakeet v2 on his turns; 883 measured it served through HTTP on
#: gx10-2 at p95 211 ms, none over 400 (results 883). These are the gateway's
#: DEFAULTS: `deploy/gx10-2/stt-second-pass-cohere.service` binds the speech
#: box's one address on :18807 and answers `/v1/models` with this id, and the
#: request asks for English (its card: pass the language on short clips).
#: `MODEL` above, :18804 and an empty language are the way back, in
#: gx10-1's `brain.env`; the Parakeet unit is not stopped by the swap.
CANDIDATE_MODEL = "cohere-transcribe-2.0"
CANDIDATE_URL = "http://192.168.88.3:18807/v1/audio/transcriptions"
CANDIDATE_LANGUAGE = "en"

#: BRIEF 710b: THE ID IS THE SERVER'S, READ FROM ITS `/v1/models`. Ryan,
#: 2026-11-30: "Swap the second listen for the english-only version". The
#: swap is the second-listen unit's model path (v3 -> v2), not a brain
#: setting, and NeMo-Speech.cpp ignores the request's `model` field (bench
#: 710b: the same answer for `parakeet-tdt` and for a made-up name). So a
#: configured string would go on reading `parakeet-tdt` on every row across
#: the swap and his fifty-turn comparison could not be split by model. The
#: gateway reads `data[0].id` from the server it sends to
#: (`parakeet-tdt-0.6b-v3.oss-align.q8_0` before, `parakeet-tdt-0.6b-v2.q8_0`
#: after), sends it, and the row records it. The configured `model`
#: (`BRAIN_VOICE_SECOND_PASS_MODEL`) is the FALLBACK, used until the first
#: read lands and whenever none ever has.
#:
#: OFF THE TURN'S PATH. A read is a daemon thread started when the id is
#: older than `SERVED_MODEL_TTL_S` (or after a request that reached no
#: server, which is what a unit restart looks like); the turn uses the id
#: already held and never waits on the read. A failed read keeps the last
#: id: a server that does not answer has said nothing about which model it
#: loaded.
SERVED_MODEL_TTL_S = 60.0
SERVED_MODEL_READ_TIMEOUT_S = 2.0


def models_url(url: str) -> str:
    """The `/v1/models` route of the server `url` (its transcription route) is on."""
    from urllib.parse import urlsplit, urlunsplit
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, "/v1/models", "", ""))


def served_id_from_payload(payload: object) -> str | None:
    """`data[0].id` of a `/v1/models` answer, or `None` when it names none."""
    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return None
    ident = data[0].get("id")
    return ident.strip() if isinstance(ident, str) and ident.strip() else None


def _read_served_id(url: str, key: str | None, timeout_s: float) -> str | None:
    """One `GET /v1/models` (keyed, as the live unit is). Raises on failure."""
    req = urllib.request.Request(models_url(url), method="GET")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(req, timeout=timeout_s) as r:
        return served_id_from_payload(json.loads(r.read().decode()))


def _spawn(fn) -> None:
    threading.Thread(target=fn, name="second-pass-models", daemon=True).start()


class ServedModel:
    """BRIEF 710b: which model the second-listen server says it serves.

    DISABLED until `enable` -- the gateway's mount enables it when the second
    pass is on -- so a test or a bench that never mounts a gateway reads
    nothing and sends the configured model, exactly the bytes it sent before.
    `read`, `clock` and `spawn` are seams for tests; production reads over
    HTTP in a daemon thread.
    """

    def __init__(self, *, read=_read_served_id, clock=time.monotonic,
                 spawn=_spawn, ttl_s: float = SERVED_MODEL_TTL_S) -> None:
        self._read = read
        self._clock = clock
        self._spawn = spawn
        self._ttl_s = float(ttl_s)
        self._lock = threading.Lock()
        self._enabled = False
        self._key: str | None = None
        #: url -> (id or None, monotonic stamp of the last read attempt)
        self._ids: dict[str, tuple[str | None, float]] = {}
        self._busy: set[str] = set()

    def enable(self, key: str | None = None) -> None:
        with self._lock:
            self._enabled = True
            self._key = key or None

    @property
    def enabled(self) -> bool:
        return self._enabled

    def current(self, url: str) -> str | None:
        """The id last read from `url`'s server; `None` before any read."""
        with self._lock:
            entry = self._ids.get(url)
        return entry[0] if entry else None

    def refresh(self, url: str) -> str | None:
        """Read now (blocking). A failed read keeps the last id."""
        try:
            ident = self._read(url, self._key, SERVED_MODEL_READ_TIMEOUT_S)
        except Exception as e:  # noqa: BLE001 - a read never reaches the turn
            log.info("voice: second pass /v1/models read failed (%s)",
                     type(e).__name__)
            ident = None
        with self._lock:
            prev = self._ids.get(url)
            if ident is None and prev is not None:
                ident = prev[0]
            elif ident is not None and (prev is None or prev[0] != ident):
                log.info("voice: second pass serves %s", ident)
            self._ids[url] = (ident, self._clock())
            self._busy.discard(url)
        return ident

    def model_for(self, url: str, fallback: str) -> str:
        """The id to send to `url` now; starts a read if the one held is old."""
        if not self._enabled:
            return fallback
        start = False
        with self._lock:
            entry = self._ids.get(url)
            stale = entry is None or self._clock() - entry[1] >= self._ttl_s
            if stale and url not in self._busy:
                self._busy.add(url)
                start = True
        if start:
            self._spawn(lambda: self.refresh(url))
        return self.current(url) or fallback

    def note_failure(self, url: str, http_status: int | None) -> None:
        """A request failed. With no HTTP status it reached no server (a
        restart, say), so the id is read again on the next turn; a server
        that answered with a status is still the server that was read."""
        if http_status is not None:
            return
        with self._lock:
            entry = self._ids.get(url)
            if entry is not None:
                self._ids[url] = (entry[0], float("-inf"))

    def snapshot(self) -> dict[str, str | None]:
        """`/health.voice`: the id held (the gateway has one second-listen
        server), `None` before any read has named one."""
        with self._lock:
            held = [e[0] for e in self._ids.values() if e[0]]
        return {SERVED_HEALTH_KEY: held[0] if len(held) == 1
                else (", ".join(sorted(held)) or None)}


SERVED_HEALTH_KEY = "second_pass_served_model"
SERVED_MODEL = ServedModel()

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

#: TASK 297: HOW MUCH AUDIO IS KEPT IN FRONT OF THE VAD'S OPEN.
#:
#: `mark_onset` is called from the `speech_start` event, and the VAD does not
#: raise that event at the first voiced sample: Silero opens after
#: `VAD_MIN_SPEECH_S` (0.10 s) of CONSECUTIVE speech, scored on 512-sample
#: (32 ms) windows, and the socket frame carrying the window may itself be
#: longer. So the first phoneme is already behind the mark and a trim exactly
#: at the mark would clip it.
#:
#: 0.5 s is five times that open latency. THE TWO ERRORS ARE NOT SYMMETRIC:
#: too little cuts into his first word, which the second pass exists to get
#: right; too much leaves half a second of room in front of it, which every
#: ordinary utterance already has and which is three orders of magnitude
#: below the 60 s heads results 297 section 3 measured. The value is pinned
#: by `test_the_pre_roll_keeps_the_syllable_the_vad_opened_on`.
#:
#: BRIEF 746 (1): 1.0 s, AND A SETTING. Ryan, 2026-12-02: "the onset of
#: sentances is being clipped slighltly, the first word is too often not
#: correct". The VAD opens late on a soft first word, and at 0.5 s the clip
#: began mid-word or after it: the passes disagreed on his first word in 20.1%
#: of turns against 11.7% for any other word. This is the DEFAULT of the
#: console setting `PRE_ROLL_KNOB`, read at each turn's onset
#: (`pre_roll_s`); 0.5 is the way back, written on the console.
#:
#: DECISION 346 (Ryan: "let's set it to 0.65s"): the default is 0.65 s.
ONSET_PRE_ROLL_S = 0.65
PRE_ROLL_WAY_BACK_S = 0.5
PRE_ROLL_KNOB = "hearing.pre_roll_s"
PRE_ROLL_MIN_S = 0.0
PRE_ROLL_MAX_S = 3.0
PRE_ROLL_DESCRIPTION = (
    "Seconds of audio the second listen keeps in front of the moment the voice "
    "detector heard him start. The detector opens late on a soft first word, so "
    "too little cuts his first word off; 0.65 since decision 346, 0.5 the way back. "
    "Read at his next turn's start.")


#: BRIEF 782: ON A BRIEF UTTERANCE THE FIRST LISTEN STANDS. Planning,
#: 2026-12-04, on his live pairs: where the two listens differ in words on a
#: brief turn, the first is the right or nearer one every time it can be told
#: ("Hey Robot." / "A robot?" at 0.80 s voiced, "Sleepy" / "Slippy." 0.83,
#: "Oh. Okay." / "Okay." 0.51, "The fridge." / "The French." 0.93, "The
#: friends" / "Left main short." 0.96) and the second in none; on the long
#: turns the second is the better. The setting is the voiced span at or under
#: which the first stands (`RULE_FIRST_BRIEF`); 0 ends the rule. Read once per
#: turn, at the commit (`first_stands_under_s`).
FIRST_STANDS_UNDER_S = 1.2
FIRST_STANDS_KNOB = "hearing.first_stands_under_s"
FIRST_STANDS_MIN_S = 0.0
FIRST_STANDS_MAX_S = 5.0
FIRST_STANDS_DESCRIPTION = (
    "Seconds of his voice at or under which the first listen's words stand when "
    "the two listens differ in words: on a brief utterance the streaming listen "
    "is the nearer one. Equal words keep the second listen's text. 0 ends the "
    "rule. Read at his next turn's end.")


def first_stands_under_s(store: object) -> float:
    """BRIEF 782: the setting now, from its `knobs` row inside its bounds; the
    default with no store, no row or an unreadable one. ONE read per turn, at
    the commit. Never raises."""
    if store is None:
        return FIRST_STANDS_UNDER_S
    try:
        row = store.get("knobs", FIRST_STANDS_KNOB)  # type: ignore[attr-defined]
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None:
            return FIRST_STANDS_UNDER_S
        return min(FIRST_STANDS_MAX_S, max(FIRST_STANDS_MIN_S, float(value)))
    except Exception:  # noqa: BLE001 - a failed read hears with the default
        log.warning("voice: the first-stands setting could not be read", exc_info=True)
        return FIRST_STANDS_UNDER_S


def _even(n: float) -> int:
    """A byte count on a sample boundary (PCM16: two bytes a sample)."""
    return int(n) // 2 * 2


def pre_roll_s(store: object) -> float:
    """BRIEF 746 (1): the pre-roll now, from its `knobs` row inside its bounds;
    the default with no store, no row or an unreadable one. ONE read, made
    once per turn at the onset. Never raises."""
    if store is None:
        return ONSET_PRE_ROLL_S
    try:
        row = store.get("knobs", PRE_ROLL_KNOB)  # type: ignore[attr-defined]
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None:
            return ONSET_PRE_ROLL_S
        return min(PRE_ROLL_MAX_S, max(PRE_ROLL_MIN_S, float(value)))
    except Exception:  # noqa: BLE001 - a failed read hears with the default
        log.warning("voice: the pre-roll setting could not be read", exc_info=True)
        return ONSET_PRE_ROLL_S


#: BRIEF 746 (2): HOW FAR IN FRONT OF THE FIRST PARTIAL'S ARRIVAL A CLIP
#: REACHES when that partial came before the VAD's open less the pre-roll (the
#: VAD opened late on words the streaming pass already had: 12-02T23:58:11Z,
#: "It should be able to uh reproduce this the brackets." heard by the second
#: listen as "The correct.", its clip beginning 1.94 s after the partial).
#:
#: A partial is stamped when it ARRIVES, after the audio of its first word. On
#: gx10-1's onset turns since 2026-12-02T03:30Z (n=1,308 with the partial after
#: the clip's start, `turn_marks`: anchor_ts + marks_ms.first_partial -
#: turn_started_utc, clip start = the VAD's open - 0.5) the first partial
#: arrived 0.41 s after the VAD's open at p50 and 0.85 s at p90, and the VAD
#: opens 0.10 s (`VAD_MIN_SPEECH_S`) after the first voiced sample. 1.0 s is
#: that p90 plus the open latency, rounded up.
FIRST_PARTIAL_MARGIN_S = 1.0

#: TASK 303: THE LEFT BOUND FOR A CLIP WITH NO VAD EDGE.
#:
#: `mark_onset` has one caller (results 302 section 4(b)), so a clip the VAD
#: never opened on keeps everything since the previous final, up to
#: `MAX_BUFFER_S`. Results 301: two of gx10-1's 16 live clips were back at the
#: 60 s cap with `lead_s` 0.0, which is the shape results 297 section 3 found
#: behind a phantom head on 20 of 22 capped clips.
#:
#: **HOW THIS VALUE WAS SET, AND WHAT IT IS NOT.** The population that would
#: measure it directly -- real-speech clips with NO onset -- is **n = 2** in
#: the whole record and both rows sit AT the cap, so their speech length is
#: not recoverable from the row. The constant is therefore NOT a measured
#: bound. It is a margin over the only measured quantity the row fields carry:
#: the 13 real-speech clips the onset trim DID bound, whose lengths run
#: 1.204 s to **3.348 s** (results 303 section 2 prints the query and the n),
#: a maximum that already includes `ONSET_PRE_ROLL_S`. 10.0 s is three times
#: that maximum.
#:
#: **THE COST IS NAMED, NOT ELIMINATED.** An utterance longer than this that
#: the VAD never opened on would be clipped at the head. The record holds no
#: such row, and `MAX_BUFFER_S`'s own note puts Ryan's longest recorded turn
#: at 35.3 s of audio -- which is above this bound. The case is narrowed
#: rather than argued away: the bound applies ONLY when the VAD was OBSERVED
#: to run and never opened, which is itself evidence against a long
#: utterance. A build with no VAD at all takes neither branch
#: (`BOUND_UNCLASSIFIED`).
MAX_NO_ONSET_CLIP_S = 10.0

#: TASK 303: WHICH LEFT BOUND A CLIP GOT. Three states, because there are
#: three (CLAUDE.md: a zero whose subject was not observable is absent, not
#: clean):
#:
#:   `onset`        -- the VAD opened and `mark_onset` trimmed the head.
#:   `no_onset`     -- the VAD RAN (frames were scored) and never opened, so
#:                     `MAX_NO_ONSET_CLIP_S` bounded the clip instead.
#:   `unclassified` -- the VAD scored NO frame at all for this clip, so
#:                     whether there was an onset is not a fact this process
#:                     holds. The old behaviour stands and nothing is trimmed.
#:
#: The third is a real build: `vad.load_vad` returns `None` on a missing model
#: or a missing onnxruntime, and the socket then raises no `speech_start` and
#: taps no frame. `cut.py` records exactly the same absence as `vad: false`.
BOUND_ONSET = "onset"
BOUND_NO_ONSET = "no_onset"
BOUND_UNCLASSIFIED = "unclassified"

#: TASK 303: `stt_source` GAINS A FIFTH VALUE -- the second pass declined to
#: commit anything because nothing was heard. It is a `stt_source` value and
#: not a flag so the existing GROUP BY counts it without a parse, which is the
#: rule the four above were written under.
SOURCE_NO_SPEECH = "second_pass_no_speech"

#: The `second_pass_reason` field's one value today. A reason STRING rather
#: than a boolean because the next refusal this path grows must be countable
#: apart from this one, and because "why did the robot not answer" is the
#: question the row is read for.
REASON_NO_SPEECH = "no_streaming_text_and_vad_under_threshold"

#: BRIEF 710: HE IS NEVER TRANSCRIBED IN RUSSIAN. Ryan: "the transcriber
#: sometimes picks up russian, I thought we were using an english only STT".
#: The first listen is English only; this listen is Parakeet TDT 0.6b v3,
#: which is MULTILINGUAL (25 European languages) and picks the language
#: itself. Fourteen days of the live session to 2026-11-30T07:38Z hold eleven
#: stored texts with letters outside the Latin script, all Cyrillic, and all
#: eleven were this listen's text written over an English first listen
#: ("Vichy good to see you." -> "Вичи, катесию.").
#:
#: **THE REQUEST CANNOT ASK FOR ENGLISH ON THIS MODEL.** NeMo-Speech.cpp
#: v0.1.0 reads a `language` form field (server/http/http_server.cpp:554)
#: but applies it to decoding only `if (model_->has_prompt())`
#: (src/asr/recognizer.cpp:578), which is `num_prompts_ > 0`
#: (src/asr/model.h:250) read from `asr.rnnt.num_prompts`
#: (src/asr/model.cpp:1602) -- and the live GGUF carries 0. So the answer is
#: refused here instead: a text with ANY letter outside the Latin script is
#: not written over the first listen, which stands exactly as it does on a
#: missed deadline. An accented Latin letter is Latin. A sixth `stt_source`
#: value, with a reason, so the existing GROUP BY counts it; and a process
#: counter on `/health.voice` (`REFUSALS`).
SOURCE_NOT_LATIN = "second_pass_not_latin"
REASON_NOT_LATIN = "second_pass_text_not_latin_script"


def _is_latin_letter(ch: str) -> bool:
    #: Basic Latin through Latin Extended-B is all Latin letters (and the
    #: two ordinal indicators); above it the Unicode name says so.
    return ord(ch) < 0x0250 or unicodedata.name(ch, "").startswith(
        ("LATIN ", "FULLWIDTH LATIN "))


def non_latin_letters(text: str | None) -> str:
    """BRIEF 710: the letters in `text` that are not Latin script, in order.

    Letters only: digits, punctuation, symbols and combining marks (a
    decomposed accent) are no script's evidence, and a modifier letter (an
    apostrophe-like `ʼ`) is not either.
    """
    return "".join(ch for ch in (text or "")
                   if ch.isalpha() and unicodedata.category(ch) != "Lm"
                   and not _is_latin_letter(ch))


class RefusalCounts:
    """BRIEF 710: `/health.voice.second_pass_not_latin` since the process
    began -- committed turns whose second listen was refused for its script.
    Counted at the commit (`session._maybe_second_pass`), never on the
    speculative start's listen, so one turn is one count."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._n = 0

    def note(self) -> None:
        with self._lock:
            self._n += 1

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return {HEALTH_KEY: self._n}

    def reset(self) -> None:
        """Tests, and nothing else."""
        with self._lock:
            self._n = 0


HEALTH_KEY = "second_pass_not_latin"
REFUSALS = RefusalCounts()


class UtteranceBuffer:
    """The committed utterance's audio, bounded, oldest dropped first.

    The gateway did not keep this before: `MicIngest` counts bytes and
    `SttSessionClock` counts what reached the engine socket, but nothing held
    the samples, because until now nothing needed to re-read them.

    **TASK 297: THE CLIP STARTS AT THE SPEECH ONSET, NOT AT THE PREVIOUS
    FINAL.** This docstring said "the committed utterance's audio" from the
    day it was written and the code never made it true. `take` empties the
    buffer, so the span is bounded on the RIGHT by the final -- but nothing
    bounded it on the LEFT, so every mic frame since the previous final was
    in the clip: the robot's own reply through the microphone, an empty room,
    an hour of nothing, up to the 60 s cap. Results 297 section 3 measured
    what that costs with Granite on the far end: a phantom "thank you" in
    front of his words on **20 of 22** clips that hit the cap, against 7 of
    314 under it, and 0 of 377 on the Parakeet control, which was present and
    found 51 strict prepends of its own. Length is the occasion; the engine
    is the author.

    `mark_onset` is the left bound. It is called on the VAD's `speech_start`
    -- the mark the gateway already had and did not use here -- and drops
    everything in front of it bar `ONSET_PRE_ROLL_S`. ONLY THE FIRST ONSET
    AFTER A FINAL COUNTS, which mirrors `turn_end.TurnEndpointer`'s own
    `_speech_start_at` exactly: that field is set on the first `speech_start`
    of a turn, survives a pause that does not finalise, and is cleared in
    `_reset_turn`. A clip that began at the LAST onset would cut his sentence
    in half at the first breath.

    **WITH NO ONSET THE OLD BEHAVIOUR STANDS.** A build whose VAD degraded
    off (`vad.load_vad` returns `None` on a missing model or a missing
    onnxruntime) raises no `speech_start`, so nothing marks, and `take`
    returns the whole buffer exactly as it did before. The second pass is an
    improvement on a path that must keep working without it, and that
    contract covers this too.
    """

    __slots__ = ("_chunks", "_walls", "_bytes", "_onset_marked", "lead_s",
                 "truncated", "_vad_frames", "peak_prob", "bound", "_pos0",
                 "_partial_at", "_pre_roll", "pre_roll_used", "reached_partial")

    def __init__(self, pre_roll=None) -> None:
        #: BRIEF 746 (1): where `mark_onset` reads the pre-roll when it is
        #: given none -- the session hands `second_pass.pre_roll_s` over its
        #: store, so the console's setting is read at each turn's onset. `None`
        #: is the module default.
        self._pre_roll = pre_roll
        #: BRIEF 746 (2): the clip's positions are counted in bytes from its
        #: own first frame: `_pos0` is the position of the buffer's head now
        #: (what the trims and the cap have dropped), `_partial_at` the end of
        #: the buffer when the streaming pass's first partial ARRIVED.
        self._pos0 = 0
        self._partial_at: int | None = None
        #: The pre-roll the onset trim used (`None` before one), for the row.
        self.pre_roll_used: float | None = None
        #: True when the clip's left edge is the first partial less the
        #: margin rather than the onset less the pre-roll.
        self.reached_partial = False
        self._chunks: list[bytes] = []
        #: BRIEF 437: each chunk's arrival on the box's clock (`time.time()`),
        #: index for index with `_chunks`, so the clip's first frame carries
        #: its own moment and the turn's start is read, not derived.
        self._walls: list[float] = []
        self._bytes = 0
        #: TASK 303: HOW MANY VAD WINDOWS WERE SCORED over this clip, and the
        #: highest probability any of them returned. Results 302 section 4
        #: read `__slots__` and found no measure of speech here at all, so
        #: "was there speech" could not be asked of a clip: a second of
        #: digital silence read exactly as a second of his voice. These two
        #: are that measure, and they are TWO and not one on purpose --
        #: `peak_prob` stays `None` until a frame is scored, so a build whose
        #: VAD never ran reports an ABSENT peak rather than a clean 0.0.
        self._vad_frames = 0
        self.peak_prob: float | None = None
        #: TASK 303: which left bound this clip got, one of the three
        #: `BOUND_*` values, set by `seal`. `None` until sealed.
        self.bound: str | None = None
        #: TASK 297: an onset has bounded THIS clip on the left already, so a
        #: second `speech_start` before the final is ignored.
        self._onset_marked = False
        #: TASK 297: SECONDS THE ONSET TRIM DROPPED off the head of this
        #: clip, for the row. Results 297 section 5.2 asked for it by name:
        #: the leading non-speech was derivable only from `mic.seconds`
        #: deltas between consecutive rows, which is the derivation that cost
        #: gx10-1 two passes to get right.
        self.lead_s = 0.0
        #: True when the cap dropped audio from this utterance, so a reader
        #: knows the second pass saw less than the streaming model did.
        self.truncated = False

    def add(self, pcm: bytes) -> None:
        if not pcm:
            return
        self._chunks.append(pcm)
        self._walls.append(time.time())
        self._bytes += len(pcm)
        while self._bytes > MAX_BUFFER_BYTES and self._chunks:
            self.truncated = True
            n = len(self._chunks.pop(0))
            self._bytes -= n
            self._pos0 += n
            self._walls.pop(0)

    def note_partial(self) -> None:
        """BRIEF 746 (2): the streaming pass's first partial of this clip
        arrived now. Its audio is in the buffer already (the frame is added
        before it is pushed to the engine), so the buffer's end is where the
        partial's words end at the latest. Only the first counts."""
        if self._partial_at is None:
            self._partial_at = self._pos0 + self._bytes

    def first_partial_s(self, clip_bytes: int | None = None) -> float | None:
        """BRIEF 746: seconds from the clip's start to the first partial's
        arrival; negative when the clip began after it; `None` with no
        partial. `clip_bytes` is the clip's length when it is the buffer's
        tail (`peek`'s no-onset bound), else the whole buffer."""
        if self._partial_at is None:
            return None
        n = self._bytes if clip_bytes is None else int(clip_bytes)
        start = self._pos0 + self._bytes - n
        return (self._partial_at - start) / _BYTES_PER_S

    def mark_onset(self, pre_roll_s: float | None = None) -> None:
        """TASK 297: this turn's speech begins about here; drop what is before.

        Idempotent within a clip by design -- see the class docstring on why
        the FIRST onset after a final is the one that counts.

        **`truncated` IS CLEARED HERE AND THAT IS NOT A CHANGE OF MEANING.**
        The field's own comment says "the cap dropped audio from this
        utterance, so the second pass saw less than the streaming model did".
        Audio the cap dropped BEFORE the onset was never part of the
        utterance, so a row that reported it was answering a different
        question than the one it was asked. What the cap drops after this
        point is a 60 s utterance and is reported exactly as before.
        """
        if self._onset_marked:
            return
        self._onset_marked = True
        if pre_roll_s is None:
            pre_roll_s = (self._pre_roll() if callable(self._pre_roll)
                          else ONSET_PRE_ROLL_S)
        self.pre_roll_used = max(0.0, float(pre_roll_s))
        onset_at = self._pos0 + self._bytes
        left = onset_at - _even(self.pre_roll_used * _BYTES_PER_S)
        #: BRIEF 746 (2): the streaming pass already had words from before
        #: the VAD's open less the pre-roll, so the clip reaches back to the
        #: first partial's arrival less the margin -- bounded by the ring
        #: (`_pos0`: nothing older is held).
        if self._partial_at is not None and self._partial_at < left:
            left = self._partial_at - _even(FIRST_PARTIAL_MARGIN_S * _BYTES_PER_S)
            self.reached_partial = True
        self._drop_head(max(0, left - self._pos0))
        self.truncated = False

    def _drop_head(self, n: int) -> None:
        """Drop `n` bytes off the front, splitting a chunk if it straddles."""
        if n <= 0:
            return
        n = min(n, self._bytes)
        self.lead_s += n / _BYTES_PER_S
        self._bytes -= n
        self._pos0 += n
        while n and self._chunks:
            head = self._chunks[0]
            if len(head) <= n:
                n -= len(head)
                self._chunks.pop(0)
                self._walls.pop(0)
            else:
                self._chunks[0] = head[n:]
                n = 0

    def note_vad(self, prob: float) -> None:
        """TASK 303: one scored VAD window landed on this clip.

        Called off `vad.on_frame`, the same tap `cut.CutTap.note` already
        sits on -- the per-window probability exists nowhere else in the
        process. The entire cost is a counter and a compare, which is the
        budget `cut.py`'s header argues for on that line.

        **THE PEAK IS OVER THE BUFFER'S SPAN, WHICH CONTAINS THE CLIP.** The
        onset trim may drop audio off the head after some of these frames
        were scored, so the peak can describe a window the engine was never
        sent. That direction is the safe one and it is deliberate: a peak
        UNDER the threshold over the wider span proves the narrower clip was
        under it too, and a peak over the threshold that came from dropped
        audio can only make the gateway commit, never refuse.
        """
        self._vad_frames += 1
        value = float(prob)
        if self.peak_prob is None or value > self.peak_prob:
            self.peak_prob = value

    def seal(self, max_no_onset_s: float = MAX_NO_ONSET_CLIP_S) -> str:
        """TASK 303: apply the left bound this clip gets, and name which one.

        Called once per final from `session._maybe_second_pass`, BEFORE
        `lead_s` and `seconds` are read, because the no-onset bound moves
        both -- the same reason the read sits above `take`.

        Three states, three answers, and the third is the one that costs
        something to get right. With no onset and no scored frame this
        process cannot say the VAD declined; it can only say the VAD was
        never asked. Bounding there would cut the head off a long utterance
        on exactly the build that has no VAD to put it back, so the old
        behaviour stands and the row says `unclassified`.

        **`truncated` IS NOT CLEARED HERE**, and that is the difference from
        `mark_onset`. There the cap's drop was provably outside the utterance
        because the onset said where the utterance began. Here nothing says
        that, so a clip the cap bit is still a clip the second pass saw less
        of than the streaming model did, which is the field's own meaning.
        """
        if self._onset_marked:
            self.bound = BOUND_ONSET
        elif self._vad_frames == 0:
            self.bound = BOUND_UNCLASSIFIED
        else:
            self.bound = BOUND_NO_ONSET
            keep = int(max(0.0, float(max_no_onset_s)) * _BYTES_PER_S)
            self._drop_head(self._bytes - keep)
        return self.bound

    def peek(self, max_no_onset_s: float = MAX_NO_ONSET_CLIP_S) -> bytes:
        """BRIEF 672: the clip `seal` and `take` would give NOW, and nothing
        changes: the speculative start's second listen at his pause reads the
        same bytes the commit's will, less the quiet after them."""
        pcm = b"".join(self._chunks)
        if not self._onset_marked and self._vad_frames:
            keep = int(max(0.0, float(max_no_onset_s)) * _BYTES_PER_S)
            pcm = pcm[max(0, len(pcm) - keep):]
        return pcm

    def take(self) -> bytes:
        """The utterance, and the buffer is reset for the next one.

        TASK 297: the onset mark is reset here too, so the next clip is
        bounded by the next turn's own onset and never by this one's.
        `lead_s` is read BEFORE this call (`session._maybe_second_pass`), for
        the same reason `truncated` is: it describes the clip being taken.
        """
        pcm = b"".join(self._chunks)
        self._chunks, self._walls, self._bytes = [], [], 0
        self._onset_marked = False
        self.lead_s = 0.0
        self._clear_746()
        #: TASK 303: the speech measure and the bound are per CLIP, taken with
        #: it. A peak surviving into the next clip is the `_take_stt_source`
        #: fault (task 108 B.7) in a new field.
        self._vad_frames = 0
        self.peak_prob = None
        self.bound = None
        return pcm

    def _clear_746(self) -> None:
        self._pos0 = 0
        self._partial_at = None
        self.pre_roll_used = None
        self.reached_partial = False

    def reset(self) -> None:
        self._chunks, self._walls, self._bytes = [], [], 0
        self._onset_marked = False
        self._clear_746()
        self.lead_s = 0.0
        self.truncated = False
        self._vad_frames = 0
        self.peak_prob = None
        self.bound = None

    @property
    def seconds(self) -> float:
        return self._bytes / _BYTES_PER_S

    @property
    def started_wall(self) -> float | None:
        """BRIEF 437: when the clip's first frame arrived, `None` when empty.

        The turn's start as the gateway saw it begin: the first frame that is
        still in the clip after the onset trim and the bounds, read with
        `seconds` above `take`. A chunk the trim split keeps its own arrival.
        """
        return self._walls[0] if self._walls else None


#: BRIEF 746 (3): WHICH RULE MADE THE TEXT, on the row as `second_pass_rule`
#: whenever the second listen answered in time with Latin words (`None` on
#: every other source). In the order they are asked:
#:
#:   `first_pass_clip_late` -- the clip began after the first partial arrived
#:       (12-02T23:58:11Z: "It should be able to uh reproduce this the
#:       brackets." against "The correct."): the second listen heard a later
#:       piece, so the first pass stands whole.
#:   `first_pass_short`     -- the second listen holds fewer than half the
#:       first pass's words: the first pass stands whole.
#:   `first_pass_brief`     -- BRIEF 782: the utterance's voiced span (the
#:       gateway VAD's own, `TurnEndpointer.last_voiced_s`) is at or under
#:       `hearing.first_stands_under_s` and the two listens differ in words
#:       (`readings.bare_words`): the first pass stands whole. Equal words go
#:       on to the rules below (the second's punctuation is the better); an
#:       empty first pass never stands by it; no span measured, no rule.
#:   `head_kept`            -- the second listen is the first pass from its
#:       k-th word on ("I could put it in your servos." against "put it in
#:       your servos."): the first pass's leading k words go in front of it.
#:       BRIEF 788: not when those k words (`readings.bare_words`) are the
#:       second listen's own leading words -- a stutter, not a clipped head.
#:   `second_listen`        -- everything else: the second listen stands, as
#:       before (it fixes heads too: "Stop tap cucumber" -> "Chopped up
#:       cucumber"). Two different first words are never guessed between
#:       ("Hey robot." / "See Robot."): that is the pre-roll's to fix.
RULE_CLIP_LATE = "first_pass_clip_late"
RULE_SHORT = "first_pass_short"
RULE_FIRST_BRIEF = "first_pass_brief"
RULE_HEAD_KEPT = "head_kept"
RULE_SECOND_LISTEN = "second_listen"
#: BRIEF 800: the first listen was lost (its socket ended or its commit
#: failed after speech was heard), so there is no final to weigh: the second
#: listen's words stand, whatever partial the first left behind.
RULE_FIRST_LOST = "first_pass_lost"

#: BRIEF 800: how a turn whose first listen was lost was settled, on the
#: `turn_marks` row's `first_pass_lost` (`None` on every other turn).
LOST_SECOND_LISTEN = "second_listen"
LOST_SECOND_EMPTY = "second_empty"
LOST_SECOND_ERROR = "second_error"
LOST_SECOND_TIMEOUT = "second_timeout"
LOST_SECOND_REFUSED = "second_refused"
LOST_NO_SPEECH = "no_speech"
LOST_NO_AUDIO = "no_audio"


def lost_settle(result: SecondPassResult) -> str:
    """BRIEF 800: which way a lost first listen's turn settled -- on the
    second listen's words, or closed (from the partial, empty or not) because
    the second listen was empty, errored, late, refused or had nothing."""
    if result.source == SOURCE_SECOND_PASS:
        return LOST_SECOND_LISTEN
    if result.source == SOURCE_TIMEOUT:
        return LOST_SECOND_TIMEOUT
    if result.source == SOURCE_NOT_LATIN:
        return LOST_SECOND_REFUSED
    if result.source == SOURCE_NO_SPEECH:
        return LOST_NO_SPEECH
    if result.source == SOURCE_ERROR:
        return LOST_SECOND_EMPTY if result.second_text == "" else LOST_SECOND_ERROR
    return LOST_NO_AUDIO


def _norm(token: str) -> str:
    """A word as the rules compare it: lower case, the punctuation around
    it gone, an apostrophe inside it kept ("I'm", "it's")."""
    return token.strip(".,!?;:\"()[]{}-–—…'").lower()


def _words(text: str) -> list[tuple[str, str]]:
    """(as written, as compared) for each word of `text`; a token that is
    only punctuation is no word."""
    out = []
    for tok in (text or "").split():
        n = _norm(tok)
        if n:
            out.append((tok, n))
    return out


def settle(first: str, second: str, *,
           first_partial_s: float | None = None,
           voiced_s: float | None = None,
           first_stands_under_s: float = FIRST_STANDS_UNDER_S) -> tuple[str, str]:
    """BRIEF 746 (3): the text the turn carries from the two listens, and
    the rule that made it. PURE; on the two texts, the clip's timing and
    (BRIEF 782) the utterance's voiced span against the setting."""
    s_words, t_words = _words(first), _words(second)
    if first_partial_s is not None and first_partial_s < 0.0 and s_words:
        return first, RULE_CLIP_LATE
    first_bare = bare_words(first)
    if (voiced_s is not None and first_stands_under_s > 0.0
            and float(voiced_s) <= float(first_stands_under_s)
            and first_bare and first_bare != bare_words(second)):
        return first, RULE_FIRST_BRIEF
    if len(t_words) * 2 < len(s_words):
        return first, RULE_SHORT
    s_norm, t_norm = [n for _, n in s_words], [n for _, n in t_words]
    for k in range(1, len(s_norm)):
        if s_norm[k:] == t_norm:
            head = " ".join(tok for tok, _ in s_words[:k])
            #: BRIEF 788: a head that is the second listen's own opening
            #: words again is the streaming pass repeating itself, not a
            #: clipped first word ("I'd remove that I'd remove that robot."
            #: against "I'd remove that robot.", live 17:52:01Z): the
            #: second stands.
            head_bare, second_bare = bare_words(head), bare_words(second)
            if head_bare and (second_bare + " ").startswith(head_bare + " "):
                break
            body = (second or "").strip()
            lead = s_words[k][0]
            #: The second listen capitalises its own first word as a
            #: sentence's; in his sentence it is the k-th word, as written.
            if body and lead[:1].isalpha() and body[:1].isalpha():
                body = (lead[0] + body[1:]) if lead[0].lower() == body[0].lower() else body
            return f"{head} {body}", RULE_HEAD_KEPT
    return second, RULE_SECOND_LISTEN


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
    #: TASK 285. The model name the request CARRIED, so a `stt_source` census
    #: can be split by engine without joining to a restart's step line. It is
    #: `None` only when no request was made (no audio), which is the same
    #: case that reads `streaming` with a `None` latency -- a request that
    #: timed out or errored still names the engine it was sent to, because
    #: "Granite missed the deadline" and "Parakeet missed the deadline" are
    #: the two facts a reader of the swap most needs to tell apart.
    model: str | None = None
    #: TASK 303: WHY NOTHING WAS COMMITTED, on the one source that declines.
    #: BRIEF 710: and why the engine's answer was refused, on
    #: `SOURCE_NOT_LATIN`. `None` on every other branch. It is the
    #: field the brief asks the capture to end with and it is a STRING, so
    #: the next refusal is countable apart from this one.
    reason: str | None = None
    #: BRIEF 746 (3): which rule made `text` (`RULE_*`), `None` on every
    #: source but `SOURCE_SECOND_PASS`.
    rule: str | None = None
    #: The second listen's own returned text, kept even when a rule
    #: (`head_kept`, `first_pass_short`, `first_pass_clip_late`,
    #: `first_pass_brief`), a refusal
    #: or an empty return left `text` as the first listen's. `None` when the
    #: second listen returned nothing (no request, a timeout, an error).
    second_text: str | None = None

    @property
    def used_second_pass(self) -> bool:
        return self.source == SOURCE_SECOND_PASS

    @property
    def refused_script(self) -> bool:
        """BRIEF 710: the answer was not Latin script; the first listen stood."""
        return self.source == SOURCE_NOT_LATIN

    @property
    def committed_nothing(self) -> bool:
        """TASK 303: this capture must not become a turn."""
        return self.source == SOURCE_NO_SPEECH


def _wav(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    import struct
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) +
            b"data" + struct.pack("<I", len(pcm)) + pcm)


def _post(url: str, pcm: bytes, key: str | None, timeout_s: float,
          model: str) -> str:
    """One transcription. `model` is REQUIRED and positional on purpose.

    TASK 285. It could have been given a default equal to `MODEL`, and then a
    test double written against the four-argument signature would keep
    passing while production sent a field the double never saw. This tree has
    had that exact fault: a two-positional store double let the `tool_call`
    row never be written once in production, the `TypeError` swallowed by a
    fail-open handler (CLAUDE.md, 256). A required parameter makes a stale
    double fail loudly in the suite instead of quietly on the robot; the
    signature itself is pinned by
    `test_a_post_double_carries_production_s_signature`.
    """
    return _send(url, pcm, key, timeout_s, model, None)


def _send(url: str, pcm: bytes, key: str | None, timeout_s: float,
          model: str, language: str | None) -> str:
    """BRIEF 883: `_post`'s body, with an optional `language` field.

    `_post` passes `None`, so the default request is byte for byte what it
    was; `post_for` is the only caller that passes a language.
    """
    b = "----hexapod-second-pass"
    body = (f"--{b}\r\nContent-Disposition: form-data; "
            f"name=\"model\"\r\n\r\n{model}\r\n").encode()
    if language:
        body += (f"--{b}\r\nContent-Disposition: form-data; "
                 f"name=\"language\"\r\n\r\n{language}\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode()
    body += _wav(pcm) + b"\r\n" + f"--{b}--\r\n".encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(req, timeout=timeout_s) as r:
        return str(json.loads(r.read().decode()).get("text") or "")


def post_for(language: str | None):
    """BRIEF 883: THE CLIENT'S SWITCH. The `post` the gateway sends through.

    `BRAIN_VOICE_SECOND_PASS_LANGUAGE` empty (the default) returns `_post`
    ITSELF, so the switch off is not a lookalike but the same function and
    the same bytes. Set, it returns a function with `_post`'s five required
    parameters (task 285's pin holds for it too) that adds the `language`
    form field. 710's refusal is untouched either way: `transcribe` still
    refuses a non-Latin answer, whatever was asked for.
    """
    lang = (language or "").strip()
    if not lang:
        return _post

    def post(url: str, pcm: bytes, key: str | None, timeout_s: float,
             model: str) -> str:
        return _send(url, pcm, key, timeout_s, model, lang)

    return post


async def transcribe(
    pcm: bytes,
    streaming_text: str,
    *,
    url: str,
    api_key: str | None = None,
    deadline_ms: float = DEADLINE_MS,
    model: str = MODEL,
    peak_prob: float | None = None,
    vad_threshold: float = VAD_THRESHOLD,
    post=_post,
    served: ServedModel | None = None,
    first_partial_s: float | None = None,
    voiced_s: float | None = None,
    first_stands_under_s: float = FIRST_STANDS_UNDER_S,
    first_lost: bool = False,
) -> SecondPassResult:
    """Re-read `pcm`; return the text the gateway should act on, and why.

    BRIEF 800: `first_lost` -- the streaming socket ended or its commit
    failed after speech was heard, so `streaming_text` is at most a partial.
    The deadline is `LOST_DEADLINE_MS` (never shorter than `deadline_ms`),
    and a second listen with words stands as `RULE_FIRST_LOST` without the
    rules that weigh a first listen's final against it.

    **Fails open in every branch but one.** The second pass's text is
    returned only when it arrived inside the deadline and was non-empty;
    everything else keeps the streaming text. TASK 303 adds the one branch
    that is not fail-open and says why below.

    `peak_prob` is the highest probability the VAD scored over this clip, or
    `None` when the VAD scored nothing -- a build with no model, no
    onnxruntime, or a socket that fed no frame. The two are not the same
    answer and the difference is the whole of the new branch.
    """
    n_stream = len(streaming_text or "")
    if not pcm:
        #: NO REQUEST WAS MADE, so no engine is named: `model` stays None
        #: here and nowhere else. Every branch below sends to `model` and
        #: records it, including the ones that fail.
        return SecondPassResult(SOURCE_STREAMING, streaming_text, None,
                                n_stream, None, None)
    #: TASK 303: NO TURN FROM NOTHING, AND IT IS THE ONE BRANCH THAT DOES NOT
    #: FAIL OPEN.
    #:
    #: Results 301: at 18:40:25Z the streaming pass returned nothing
    #: (`streaming_chars` 0, empty partial), the VAD's peak over the clip was
    #: 0.0018 against its 0.5 threshold, and Granite wrote "thank you" into
    #: 2.944 s of silence 113 ms after an unmute. The gateway committed it and
    #: the robot answered it. Results 302 section 4: no predicate anywhere on
    #: this path asked whether there was speech, and `_emit_final` runs this
    #: function BEFORE `has_speech`, so an empty streaming final became a turn
    #: through the answer written over it.
    #:
    #: **BOTH HALVES ARE REQUIRED AND THE SECOND IS AN OBSERVABILITY TEST.**
    #: Streaming text present means the streaming model heard words, and the
    #: other 15 second-pass rows in his window all had some, so the refusal
    #: costs a real short reply nothing (results 301 part 6, candidate 1). A
    #: peak at or over the threshold means the VAD heard energy. And
    #: `peak_prob is None` -- the VAD scored NO frame -- is neither: it is the
    #: subject not having been observed, so the request goes out exactly as it
    #: did before. A zero that is absent rather than clean must not be read as
    #: clean (CLAUDE.md).
    #:
    #: No request is made, so no engine is named and there is no latency to
    #: report. `streaming_text` is returned because that is what the gateway
    #: acts on -- and it is empty, which is the point: `has_speech("")` is
    #: False, so `_emit_final` ends the capture with no `chat.send`.
    if (n_stream == 0 and peak_prob is not None
            and float(peak_prob) < float(vad_threshold)):
        log.info("voice: second pass declined -- no streaming text and a VAD "
                 "peak of %.4f under %.2f", float(peak_prob),
                 float(vad_threshold))
        return SecondPassResult(SOURCE_NO_SPEECH, streaming_text, None,
                                n_stream, None, None,
                                reason=REASON_NO_SPEECH)
    #: BRIEF 710b: the id the server last said it serves, the configured
    #: `model` until a read has named one (or while `served` is disabled).
    served = served or SERVED_MODEL
    model = served.model_for(url, model)
    t0 = time.monotonic()
    if first_lost:
        deadline_ms = max(float(deadline_ms), LOST_DEADLINE_MS)
    budget = max(0.001, float(deadline_ms) / 1000.0)
    try:
        text = await asyncio.wait_for(
            asyncio.to_thread(post, url, pcm, api_key, budget, model),
            timeout=budget)
    except TimeoutError:
        # A LATE REPLY IS DISCARDED, NOT CARRIED. `wait_for` cancels the wait;
        # the thread may still finish, and its answer belongs to a turn that
        # has already been acted on. Applying it to the NEXT turn is the fault
        # this tree has hit before (task 44's first-sound stamp, results 95).
        ms = (time.monotonic() - t0) * 1000.0
        log.info("voice: second pass missed its %.0f ms deadline (%.0f ms)",
                 deadline_ms, ms)
        return SecondPassResult(SOURCE_TIMEOUT, streaming_text, round(ms, 1),
                                n_stream, None, None, model=model)
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError) as e:
        ms = (time.monotonic() - t0) * 1000.0
        #: `HTTPError` subclasses `URLError`, so an auth failure already lands
        #: here rather than in the timeout branch -- the status is what was
        #: missing, not the classification.
        status = getattr(e, "code", None)
        #: BRIEF 710b: no status means no server answered -- a restart
        #: looks like this, and a restart is when the model can change.
        served.note_failure(url, status)
        log.info("voice: second pass failed (%s%s); keeping the streaming final",
                 type(e).__name__, f" {status}" if status else "")
        return SecondPassResult(SOURCE_ERROR, streaming_text, round(ms, 1),
                                n_stream, None, None,
                                http_status=int(status) if status else None,
                                model=model)
    ms = (time.monotonic() - t0) * 1000.0
    if not (text or "").strip():
        #: An empty transcript is not an improvement on a final that has words.
        return SecondPassResult(SOURCE_ERROR, streaming_text, round(ms, 1),
                                n_stream, 0, None, model=model,
                                second_text=text or "")
    if non_latin_letters(text):
        #: BRIEF 710: Cyrillic over his English. The first listen's text
        #: stands, as on a missed deadline, and the turn goes on with it.
        log.info("voice: second pass refused -- %d letter(s) outside the "
                 "Latin script; keeping the first listen's text",
                 len(non_latin_letters(text)))
        return SecondPassResult(SOURCE_NOT_LATIN, streaming_text, round(ms, 1),
                                n_stream, len(text), None, model=model,
                                reason=REASON_NOT_LATIN, second_text=text)
    #: BRIEF 746 (3): the head the first pass heard is not dropped.
    #: `first_partial_s` is the first partial's arrival from the clip's start
    #: (`UtteranceBuffer.first_partial_s`), `None` when none arrived.
    #: BRIEF 782: `voiced_s` is the VAD's voiced span for this utterance
    #: (`None` when none was measured) and the setting read at the commit.
    if first_lost:
        final, rule = text, RULE_FIRST_LOST
    else:
        final, rule = settle(streaming_text, text, first_partial_s=first_partial_s,
                             voiced_s=voiced_s,
                             first_stands_under_s=first_stands_under_s)
    return SecondPassResult(
        SOURCE_SECOND_PASS, final, round(ms, 1), n_stream, len(text),
        #: Compared on the normalised strings, so casing and surrounding
        #: space do not read as a disagreement about the words. BRIEF 859d
        #: (rider): THE TWO LISTENS are compared -- the second listen's own
        #: text, not the settled one -- so a rule that kept the first
        #: (`first_pass_brief`: "Okay." against "Over?") still reads as the
        #: two differing.
        (text or "").strip().lower() != (streaming_text or "").strip().lower(),
        model=model, rule=rule, second_text=text,
    )
