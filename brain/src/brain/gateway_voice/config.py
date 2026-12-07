"""Every knob the voice gateway reads, with its `BRAIN_VOICE_*` name.

`REWRITE-PLAN.md` 6.2: "the gateway is a module inside the brain process,
because it shares no CUDA state and the LAN hop it existed to bridge is gone."
So the route is mounted on the app that already serves `/robot` -- one
process, one app, one run engine.

**The port, decided here and recorded in the results.** The brain's `/robot`
is `18792` (body contract 1) and the Pi's `CORTEX_WS_URL` default is
`ws://<host>:18800/v1/realtime` (voice contract 1). The gateway keeps
**18800**, so the Pi's own default URL needs only its host changed, and the
one process binds *both* listeners on the *same* app: `app.py` hands uvicorn
two sockets. The consequence, and it is deliberate: every route is served on
both ports, so `/robot` answers on 18800 and `/v1/realtime` on 18792 as well.
Set `BRAIN_VOICE_PORT` equal to `BRAIN_PORT` to collapse it to one listener.

Every turn-end constant is here as well as in `turn_end.py`, because the rules
mark most of them "re-derive" and configuration is where a re-derivation
lands. The defaults are exactly the module constants.
"""

from __future__ import annotations

import dataclasses

from . import clip_ring as clip_ring_mod
from . import protocol, stt, tts, turn_end, vad
from . import second_pass as second_pass_mod
from . import speculate as speculate_mod

__all__ = ["VoiceConfig"]


def _flag(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in ("0", "false", "off", "no", "")


def _seconds(value: str | None, default: float) -> float:
    """A non-negative seconds knob. Junk reads as the default, not as 0.

    `BRAIN_VOICE_SEND_AHEAD_MAX_S=0` is the documented way back to the unpaced
    sender, so "the value could not be read" and "the operator asked for no
    pacing" must not be the same outcome -- a typo that silently turned the
    pacer off would be indistinguishable from the rollback in the results.
    """
    if value is None:
        return default
    try:
        return max(0.0, float(str(value).strip()))
    except (TypeError, ValueError):
        return default


@dataclasses.dataclass
class VoiceConfig:
    """The gateway's settings. Built by `brain.app` from the same env file."""

    enabled: bool = True
    #: Contract 1: the path and the port. `port` 0 or `port == BRAIN_PORT`
    #: means "no second listener"; the route is on the brain's port either way.
    path: str = "/v1/realtime"
    port: int = 18800
    host: str | None = None
    #: Contract 1: `Authorization: Bearer` or `?token=`. Unset means open,
    #: which is `brain/body/server.py`'s rule; Cortex closed 4401 when its
    #: `AUTH_TOKEN` was unset, and that difference is recorded in the results.
    token: str | None = None
    #: Task 09 Part C.5. Off by default: with the deployed Pi the turn already
    #: reaches the brain as `chat.send` over `/robot`, so a gateway that also
    #: submitted it would run every turn twice. `?drive=1` on the socket, or
    #: this key, turns it on -- which is what the Part C smoke uses and what
    #: body protocol v2 will make the only mode.
    drive_turns: bool = False
    #: Contract v1.1, task 10 Part C.2: accept a `tts` request with
    #: `driven: true` and speak the run the *Pi* submitted over `/robot`. On by
    #: default -- the Pi asks for it or it does not happen, and its own
    #: `TTS_DRIVEN_BY_GATEWAY` flag is the switch that matters. Off here
    #: refuses the attachment with `tts_unavailable` and restores the v1 flow
    #: for a robot whose flag was left on.
    driven_speech: bool = True
    #: Rules 4: `BARGE_IN_ENABLED` True, carried. It can only fire on a socket
    #: that both hears the user and is speaking, which the Pi's two-socket
    #: topology never produces (contract 2.3, ambiguity 11).
    barge_in: bool = True
    #: Validate every frame against the schema at the socket boundary.
    debug_frames: bool = False

    # -- STT ---------------------------------------------------------------
    #: Task 09 Part B: the STT unit's own WebSocket. The brain opens no CUDA
    #: context of its own; `stt-nemo-speech.service` owns the model.
    stt_url: str = stt.DEFAULT_STT_URL
    stt_language: str = ""
    stt_punctuation: bool = True
    stt_connect_timeout: float = 5.0
    #: Task 22. The STT engine's key. Empty means send nothing, so the local
    #: arm and any keyless engine keep working exactly as before.
    stt_key: str = ""
    #: Task 30 Part A: seconds of audio one STT socket may carry before the
    #: gateway replaces it. The STT service caps a realtime WebSocket at 512
    #: MiB of CUMULATIVE audio (4 h 26 m 40 s at 32,000 B/s under the stricter
    #: reading) and only a new socket resets that clock; the arithmetic is in
    #: `stt.SttSessionClock`.
    #:
    #: **0.0 is off, and off is today's behaviour to the byte**: one socket
    #: per gateway session, opened by the first binary frame, never replaced.
    #: The knob ships off because task 30's rule is that an unset knob changes
    #: nothing; 1800 s (57.6 MB, 11% of the cap) is the value to set on this
    #: box, and a set value is what the live check exercises.
    stt_max_session_s: float = 0.0
    #: Task 34 D.2: send `speaker_diarization: true` on every `session.update`
    #: -- the first one and every rotation -- so the engine tags each word
    #: with a speaker. **On by default**, unlike task 30's clock: this one is
    #: the task's point, the service accepts the field only before the first
    #: audio frame, and a session that does not ask transcribes for up to half
    #: an hour with no speaker. `BRAIN_VOICE_STT_DIARIZATION=0` is the way
    #: back if the STT service loses its diarizer: the gateway then records
    #: "never asked" per session instead of "refused", which is a different
    #: fact and is meant to read as one.
    stt_diarization: bool = True

    # -- VAD ---------------------------------------------------------------
    vad_model: str = vad.DEFAULT_MODEL_PATH
    vad_threshold: float = turn_end.VAD_THRESHOLD
    vad_strong_threshold: float = turn_end.VAD_STRONG_THRESHOLD
    vad_min_speech_s: float = turn_end.VAD_MIN_SPEECH_S

    # -- turn end ----------------------------------------------------------
    min_silence_s: float = turn_end.VAD_MIN_SILENCE_S
    min_turn_s: float = turn_end.VAD_MIN_TURN_S
    max_silence_s: float = turn_end.TURN_MAX_SILENCE_S
    max_speech_s: float = turn_end.TURN_MAX_SPEECH_S
    partial_stall_s: float = turn_end.TURN_MAX_PARTIAL_STALL_S
    eou_grace_s: float = turn_end.EOU_GRACE_S
    commit_timeout_s: float = turn_end.COMMIT_TIMEOUT_S

    # -- the second pass (task 108) ---------------------------------------
    #: DEFAULT OFF, and the flag is the way back. Ryan, 2026-09-25: "Let's
    #: build and enable the second-pass transcriber." It is enabled by a step
    #: line at a gated restart, not by shipping it on, so a restart that does
    #: not name it changes nothing about how the robot hears.
    second_pass: bool = False
    #: The bound LAN address of `deploy/gx10-2/stt-second-pass.service`. NOT
    #: loopback: the brain is on gx10-1 and the engine is on gx10-2, and a
    #: loopback default here would silently never reach it (results 105 B.9,
    #: where a loopback probe of a remote-bound engine read as an outage).
    #:
    #: **CHANGED 2026-10-08, TASK 147, AND THIS DEFAULT WAS LIVE.** It read
    #: ``http://192.168.200.2:18804/...`` -- the 200G fabric's /30 -- until
    #: Ryan unplugged that cable on 2026-10-07/08. THIS KEY IS NOT IN
    #: ``~/.config/hexapod/brain.env`` on gx10-1 (checked 2026-10-08 03:4xZ by
    #: key name, and absent from the live brain child's environ) while
    #: ``BRAIN_VOICE_SECOND_PASS`` is ON there, so the brain restarted at
    #: 03:00:07Z dialling THIS LITERAL: task 147 Part B.1 swept brain.env for
    #: the dead address and could not have caught it, because the address was
    #: here. 10.0.0.45:18804 answers 401 -- up AND authenticated -- read from
    #: gx10-1 at 03:46:09Z. `second_pass.transcribe` fails OPEN in every
    #: branch and logs at INFO, so the cost was a silent loss of the second
    #: pass on every turn and 0 ERROR lines; no turn was taken between the
    #: restart and this fix (0 ``voice: turn ended`` lines since 03:00Z).
    #: It takes effect at the next brain restart, not at this commit.
    #:
    #: **BRIEF 883 (decision 376): THE DEFAULT IS THE CANDIDATE**,
    #: `second_pass.CANDIDATE_URL` (gx10-2's one address, :18807). The literal
    #: above was the Parakeet unit's; gx10-1's `brain.env` names its URL.
    second_pass_url: str = second_pass_mod.CANDIDATE_URL
    #: Above the measured cold maximum of 180 ms at Ryan's longest turn
    #: (results 103 stage 1(a)), so a miss is a fault and not merely a long
    #: utterance.
    second_pass_deadline_ms: float = second_pass_mod.DEADLINE_MS
    #: TASK 285: the `model` field of the multipart request, beside the URL
    #: and the deadline because the three move together. The default is
    #: `second_pass.MODEL`, the literal `_post` carried before this knob
    #: existed, so a brain that does not set
    #: `BRAIN_VOICE_SECOND_PASS_MODEL` sends exactly the bytes it sent
    #: before. Ryan, decision 112, 2026-10-25: "I'd like to try granite as
    #: the second term live" -- `granite-speech-4.1-2b` on
    #: `192.168.88.3:18806` is the value he writes in `brain.env`, with the
    #: URL and `BRAIN_VOICE_SECOND_PASS_DEADLINE_MS=1000` beside it; the way
    #: back is the three lines reverted, Parakeet's unit never having been
    #: stopped.
    #:
    #: EMPTY READS AS THE DEFAULT, not as an empty field: the engine would
    #: 400 or silently pick its only model, and "the operator cleared the
    #: knob" must not be a way to send a request with no model in it.
    #: BRIEF 883 (decision 376): the default is the candidate's id.
    second_pass_model: str = second_pass_mod.CANDIDATE_MODEL
    #: Read from the environment like the other engine keys; the second-pass
    #: unit is keyed exactly as the streaming one is.
    second_pass_key: str = ""
    #: BRIEF 883: THE SECOND LISTEN ASKS FOR A LANGUAGE, when this is set,
    #: and the default is the candidate's `en` (decision 376). Empty sends no
    #: `language` field: the gateway posts
    #: through the same `second_pass._post` with the same bytes as before.
    #: `en` is the swap's value for Cohere Transcribe 2.0, which reads the
    #: field (its card: pass it on clips under 4 s); NeMo-Speech.cpp ignores
    #: it on the live Parakeet (710). The way back is the line removed.
    second_pass_language: str = second_pass_mod.CANDIDATE_LANGUAGE

    # -- the clip ring (brief 428) ----------------------------------------
    #: DEFAULT OFF: empty writes nothing. Where the second pass's clip is
    #: kept as a WAV, on the box the gateway runs on (`clip_ring.py`).
    clip_dir: str = ""
    #: The ring's two bounds, oldest removed first after every write.
    clip_max_n: int = clip_ring_mod.DEFAULT_MAX_N
    clip_max_mb: float = clip_ring_mod.DEFAULT_MAX_MB

    # -- TTS ---------------------------------------------------------------
    tts_url: str = "http://127.0.0.1:8013"
    tts_voice: str = "ref_voice"
    tts_model: str = "tts-1"
    tts_sample_rate: int = tts.TTS_SAMPLE_RATE
    tts_first_cut_chars: int = tts.FIRST_CUT_MAX_CHARS
    tts_later_cut_chars: int = tts.LATER_CUT_MAX_CHARS
    #: Task 10 Part C.2: the first cut's word floor (`tts.FIRST_CUT_MIN_WORDS`).
    tts_first_min_words: int = tts.FIRST_CUT_MIN_WORDS
    #: Task 28: the first cut's character floor (`tts.FIRST_CUT_MIN_CHARS`),
    #: which guards the sentence marks the word floor does not. 0 is today's
    #: behaviour; turn 2's 815 ms starve on "Ryan." is why the knob exists.
    tts_first_cut_min_chars: int = tts.FIRST_CUT_MIN_CHARS
    #: BRIEF 663: cut and synthesise a driven reply's clause 0 from the
    #: engine's first delta, before the Pi's driven socket attaches, and hold
    #: the audio here for it (`gateway_voice/presynth.py`). On (decision 220);
    #: `BRAIN_VOICE_TTS_PRESYNTH=0` is the way back to 662's attach-bound cut.
    tts_presynth: bool = True
    #: Task 22. The TTS engine's key. Empty means send no header.
    tts_key: str = ""
    #: TASK 83 PART B. **Seconds of audio the gateway may hand the socket
    #: beyond realtime playback**, and so the ceiling on how long a `barge_in`
    #: can be stuck behind PCM the Pi has not read yet. The argument for 2.0
    #: is in `protocol.SEND_AHEAD_MAX_S`, which is the default here so the
    #: reader and the writer share one constant. 0 is the way back: no
    #: pacing, the unbounded sender of every night before this one.
    send_ahead_max_s: float = protocol.SEND_AHEAD_MAX_S
    #: BRIEF 672: THE SPECULATIVE START, `BRAIN_VOICE_SPECULATE`. ON by
    #: default (decision 220: a build lands on); `0` is the way back, and with
    #: it off no pause is acted on and the engine's claim finds nothing.
    speculate: bool = True
    #: How long under the VAD threshold is a pause (`speculate.PauseWatch`).
    speculate_pause_s: float = speculate_mod.PAUSE_S

    @classmethod
    def from_env(cls, env: dict[str, str]) -> VoiceConfig:
        get = env.get
        return cls(
            enabled=_flag(get("BRAIN_VOICE_ENABLED"), True),
            path=get("BRAIN_VOICE_PATH", "/v1/realtime"),
            port=int(get("BRAIN_VOICE_PORT", "18800")),
            host=get("BRAIN_VOICE_HOST") or None,
            token=get("BRAIN_VOICE_TOKEN") or get("BRAIN_TOKEN") or None,
            drive_turns=_flag(get("BRAIN_VOICE_DRIVE_TURNS"), False),
            driven_speech=_flag(get("BRAIN_VOICE_DRIVEN_SPEECH"), True),
            barge_in=_flag(get("BRAIN_VOICE_BARGE_IN"), True),
            debug_frames=_flag(get("BRAIN_VOICE_DEBUG_FRAMES"), False),
            stt_url=get("BRAIN_VOICE_STT_URL", stt.DEFAULT_STT_URL),
            stt_language=get("BRAIN_VOICE_STT_LANGUAGE", ""),
            stt_punctuation=_flag(get("BRAIN_VOICE_STT_PUNCTUATION"), True),
            stt_connect_timeout=float(get("BRAIN_VOICE_STT_CONNECT_TIMEOUT_S", "5.0")),
            stt_key=get("BRAIN_VOICE_STT_KEY", ""),
            stt_max_session_s=float(get("BRAIN_VOICE_STT_MAX_SESSION_S", "0")),
            stt_diarization=_flag(get("BRAIN_VOICE_STT_DIARIZATION"), True),
            vad_model=get("BRAIN_VOICE_VAD_MODEL", vad.DEFAULT_MODEL_PATH),
            vad_threshold=float(get("BRAIN_VOICE_VAD_THRESHOLD", turn_end.VAD_THRESHOLD)),
            vad_strong_threshold=float(
                get("BRAIN_VOICE_VAD_STRONG_THRESHOLD", turn_end.VAD_STRONG_THRESHOLD)
            ),
            vad_min_speech_s=float(
                get("BRAIN_VOICE_VAD_MIN_SPEECH_S", turn_end.VAD_MIN_SPEECH_S)
            ),
            min_silence_s=float(get("BRAIN_VOICE_MIN_SILENCE_S", turn_end.VAD_MIN_SILENCE_S)),
            min_turn_s=float(get("BRAIN_VOICE_MIN_TURN_S", turn_end.VAD_MIN_TURN_S)),
            max_silence_s=float(get("BRAIN_VOICE_MAX_SILENCE_S", turn_end.TURN_MAX_SILENCE_S)),
            max_speech_s=float(get("BRAIN_VOICE_MAX_SPEECH_S", turn_end.TURN_MAX_SPEECH_S)),
            partial_stall_s=float(
                get("BRAIN_VOICE_PARTIAL_STALL_S", turn_end.TURN_MAX_PARTIAL_STALL_S)
            ),
            eou_grace_s=float(get("BRAIN_VOICE_EOU_GRACE_S", turn_end.EOU_GRACE_S)),
            commit_timeout_s=float(
                get("BRAIN_VOICE_COMMIT_TIMEOUT_S", turn_end.COMMIT_TIMEOUT_S)
            ),
            second_pass=_flag(get("BRAIN_VOICE_SECOND_PASS"), False),
            #: The literal is the dataclass default's, kept in step with it by
            #: `tests/rules/test_second_pass.py`; see the field above for why
            #: it moved off the fabric on 2026-10-08.
            second_pass_url=get(
                "BRAIN_VOICE_SECOND_PASS_URL", second_pass_mod.CANDIDATE_URL),
            second_pass_deadline_ms=float(get(
                "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS",
                second_pass_mod.DEADLINE_MS)),
            second_pass_model=(get("BRAIN_VOICE_SECOND_PASS_MODEL", "").strip()
                               or second_pass_mod.CANDIDATE_MODEL),
            second_pass_key=(get("BRAIN_VOICE_SECOND_PASS_KEY", "")
                             or get("BRAIN_VOICE_STT_KEY", "")),
            #: unset is the candidate's `en`; set EMPTY turns the field off
            second_pass_language=get("BRAIN_VOICE_SECOND_PASS_LANGUAGE",
                                     second_pass_mod.CANDIDATE_LANGUAGE).strip(),
            clip_dir=get("BRAIN_VOICE_CLIP_DIR", "").strip(),
            clip_max_n=int(get("BRAIN_VOICE_CLIP_MAX_N", clip_ring_mod.DEFAULT_MAX_N)),
            clip_max_mb=float(get("BRAIN_VOICE_CLIP_MAX_MB", clip_ring_mod.DEFAULT_MAX_MB)),
            tts_url=get("BRAIN_VOICE_TTS_URL", "http://127.0.0.1:8013"),
            tts_voice=get("BRAIN_VOICE_TTS_VOICE", "ref_voice"),
            tts_model=get("BRAIN_VOICE_TTS_MODEL", "tts-1"),
            tts_key=get("BRAIN_VOICE_TTS_KEY", ""),
            tts_sample_rate=int(get("BRAIN_VOICE_TTS_SAMPLE_RATE", tts.TTS_SAMPLE_RATE)),
            tts_first_cut_chars=int(
                get("BRAIN_VOICE_TTS_FIRST_CUT_CHARS", tts.FIRST_CUT_MAX_CHARS)
            ),
            tts_later_cut_chars=int(
                get("BRAIN_VOICE_TTS_LATER_CUT_CHARS", tts.LATER_CUT_MAX_CHARS)
            ),
            tts_first_min_words=int(
                get("BRAIN_VOICE_TTS_FIRST_MIN_WORDS", tts.FIRST_CUT_MIN_WORDS)
            ),
            tts_first_cut_min_chars=int(
                get("BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS", tts.FIRST_CUT_MIN_CHARS)
            ),
            tts_presynth=_flag(get("BRAIN_VOICE_TTS_PRESYNTH"), True),
            send_ahead_max_s=_seconds(
                get("BRAIN_VOICE_SEND_AHEAD_MAX_S"), protocol.SEND_AHEAD_MAX_S
            ),
            speculate=_flag(get("BRAIN_VOICE_SPECULATE"), True),
            speculate_pause_s=_seconds(
                get("BRAIN_VOICE_SPECULATE_PAUSE_S"), speculate_mod.PAUSE_S),
        )
