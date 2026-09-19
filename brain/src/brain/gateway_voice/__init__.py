"""The voice gateway: Cortex `/v1/realtime` inside the brain process.

    from brain.gateway_voice import VoiceConfig, mount_voice
    mount_voice(app, config=VoiceConfig.from_env(env),
                stt_engine=NemoSpeechEngine(), tts_engine=Qwen3TtsEngine(),
                engine=run_engine, hub=hub)

Specification: `docs/contracts/voice-protocol-v1.md` and its schema,
`docs/rules/voice-gateway.md`, `REWRITE-PLAN.md` 5.2 and 6.2, decisions 16
and 17, task 04 Part E (the STT runtime) and task 06 Part B (the TTS engine).

Layout, and where each half of the specification lands:

* `protocol.py`  every JSON frame the contract lists, built in one place, and
                 the schema check used at the socket boundary in debug mode
* `stt.py`       the task 09 Part B STT unit over its WebSocket, one session
                 per socket, plus the stub the tests use, plus task 30 Part
                 A's cumulative-audio clock and the arithmetic behind it
* `vad.py`       Silero v5 on CPU onnxruntime: the up-path vote
* `turn_end.py`  the six turn-end paths, their constants, the commit watchdog,
                 the learned-EOU stub and the (off) hallucination-filter
                 interface
* `tts.py`       the task 06 container's streaming PCM, the clause cutter and
                 the text shaping
* `marks.py`     task 10 Part A.2: the per-turn `ledger` row the session's
                 marks become, and the store sink that writes it
* `driven.py`    contract v1.1: the per-session run watcher a driven socket
                 attaches to, so the gateway can speak a run the Pi submitted
* `session.py`   one socket: the two roles, the accounting, and the wiring of
                 a `final` into the run engine
* `server.py`    the route, mounted on the app that serves `/robot`
* `config.py`    the `BRAIN_VOICE_*` keys

The one emotion-tag table this gateway maps `instruct` through is **not**
here: `REWRITE-PLAN.md` 6.1 gives it to the brain, and it lives at
`brain/context/emotion_tags.py`.
"""

from __future__ import annotations

from .config import VoiceConfig
from .driven import RunObserver, RunObservers
from .marks import (
    LEDGER_SOURCE,
    MARK_NAMES,
    TURN_MARKS_EVENT,
    build_turn_marks_row,
    store_marks_sink,
)
from .cut import CutTap, build_turn_cut_row
from .protocol import (
    ENGINE_UNAVAILABLE_CLOSE_CODE,
    ERROR_CODES,
    STT_SAMPLE_RATE,
    TTS_SAMPLE_RATE,
    UNAUTHORIZED_CLOSE_CODE,
    FrameSchemaError,
    validate_in,
    validate_out,
)
from .server import make_vad_factory, mount_voice
from .session import VoiceSession
from .stt import (
    STT_UPLOAD_LIMIT_BYTES,
    NemoSpeechWsEngine,
    SttEngine,
    SttEvent,
    SttSessionClock,
    SttStream,
    StubSttEngine,
)
from .tts import (
    FIRST_CUT_MIN_WORDS,
    ClauseCutter,
    Qwen3TtsEngine,
    StubTtsEngine,
    TtsEngine,
    TtsError,
)
from .turn_end import (
    COMMIT_TIMEOUT_S,
    EOU_GRACE_S,
    TURN_MAX_PARTIAL_STALL_S,
    TURN_MAX_SILENCE_S,
    TURN_MAX_SPEECH_S,
    VAD_MIN_SILENCE_S,
    VAD_MIN_TURN_S,
    NoHallucinationFilter,
    NoLearnedEou,
    TurnEndpointer,
)
from .vad import ScriptedVad, SileroVad, VadEvent, VadVote, load_vad

__all__ = [
    "COMMIT_TIMEOUT_S",
    "FIRST_CUT_MIN_WORDS",
    "ENGINE_UNAVAILABLE_CLOSE_CODE",
    "EOU_GRACE_S",
    "ERROR_CODES",
    "LEDGER_SOURCE",
    "MARK_NAMES",
    "STT_SAMPLE_RATE",
    "STT_UPLOAD_LIMIT_BYTES",
    "TTS_SAMPLE_RATE",
    "TURN_MARKS_EVENT",
    "TURN_MAX_PARTIAL_STALL_S",
    "TURN_MAX_SILENCE_S",
    "TURN_MAX_SPEECH_S",
    "UNAUTHORIZED_CLOSE_CODE",
    "VAD_MIN_SILENCE_S",
    "VAD_MIN_TURN_S",
    "ClauseCutter",
    "CutTap",
    "FrameSchemaError",
    "NemoSpeechWsEngine",
    "NoHallucinationFilter",
    "NoLearnedEou",
    "Qwen3TtsEngine",
    "RunObserver",
    "RunObservers",
    "ScriptedVad",
    "SileroVad",
    "SttEngine",
    "SttEvent",
    "SttSessionClock",
    "SttStream",
    "StubSttEngine",
    "StubTtsEngine",
    "TtsEngine",
    "TtsError",
    "TurnEndpointer",
    "VadEvent",
    "VadVote",
    "VoiceConfig",
    "VoiceSession",
    "build_turn_cut_row",
    "build_turn_marks_row",
    "load_vad",
    "validate_in",
    "validate_out",
    "make_vad_factory",
    "store_marks_sink",
    "mount_voice",
]
