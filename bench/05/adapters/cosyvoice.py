"""Task 05 Part C, PICK A: CosyVoice 3 on vLLM-Omni.

Model `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` @
`29e01c4e8d000f4bcd70751be16fa94bf3d85a18`, apache-2.0, served by
`bench/05/engines/cosyvoice/serve.sh` (default http://127.0.0.1:8011) out of
`/home/ryan/venvs/cosyvoice`. Build notes, versions, memory, the fa3-fwd
result and every failure: `bench/05/engines/cosyvoice/BUILD.md`.

What this adapter talks to
--------------------------
vLLM-Omni 0.28.0's OpenAI-compatible `POST /v1/audio/speech`
(`vllm_omni/entrypoints/openai/api_server.py:1336`) -- the same endpoint and
the same two request shapes as the Fish baseline, so `fish_omni.py` and this
file are one adapter family:

  stream_format="audio", response_format="pcm", stream=true
      raw PCM16 mono little-endian, no header, one chunk per code2wav mel
      chunk as it is decoded (`serving_speech.py:3565-3585` ->
      `_generate_audio_chunks`). This is the measured path.

  stream=false, response_format="wav"
      one RIFF WAV. Used once in `load()` to read the engine's native sample
      rate out of the header rather than assuming 24 kHz.

`stream=true` ALONE is not the raw path: in vllm-omni 0.28.0 it selects SSE
`speech.audio.*` events (`protocol/audio.py:88-100`); `stream_format` has to
be explicit.

Voice cloning -- and why the voice is uploaded rather than sent inline
---------------------------------------------------------------------
CosyVoice 3 has no built-in speaker: `CosyVoice3Adapter.validate()`
(`tts_adapters/cosyvoice3.py:22-40`) rejects a request without `ref_audio`
("CosyVoice3 requires 'ref_audio' ...") and without `ref_text`.

There are two ways to supply the reference and they are NOT equivalent here:

  * inline `ref_audio` + `ref_text` on every request -- correct, but it makes
    `has_inline_ref_audio` true (`serving_speech.py:3033`), which suppresses
    the speaker cache and re-runs THREE ONNX sessions (campplus x-vector, the
    s3tokenizer speech tokeniser, the mel front end) over the 29 s reference
    on EVERY item (`cosyvoice3.py:303-320`);
  * upload once to `POST /v1/audio/voices` and send `voice: <name>` --
    `_apply_uploaded_speaker()` (`serving_speech.py:949-1001`) then fills
    `ref_audio` in place from the stored file, `has_inline_ref_audio` stays
    false because it is captured BEFORE `validate()`
    (`serving_speech.py:3030-3033`, comment: "Capture inline-ref-audio status
    BEFORE validate()"), `voice_name` reaches `mm_processor_kwargs`
    (`serving_speech.py:2745-2749`) and the speaker cache hits.

This adapter uploads once in `load()`, outside the measured window, and every
item then carries only the voice name. The reference is Ryan's own clip,
`bench/05/ref/voice.wav` (24 kHz mono PCM16, 9.68 s, the clip RRRobot uploads
to Fish s2-pro as "sohee" -- `bench/05/ref/PROVENANCE.md`), with
`bench/05/ref/voice.txt` as `ref_text`. It arrived on 2026-09-05 and replaced
the LibriSpeech stand-in as the default; the stand-in
(`ref-librispeech-5105.wav`, 5105-28241-0015, 29.14 s, 16 kHz) is still in
`LIBRISPEECH_REF_WAV` / `LIBRISPEECH_REF_TEXT` and is one `--adapter-opt`
away. Both are inside the server's 1-30 s
`_REF_AUDIO_{MIN,MAX}_DURATION` window, and the server resolves and resamples
the file itself (`MediaConnector.fetch_audio_async`), so this adapter never
has to decode audio -- which matters on a box with no ffmpeg and no working
torchaudio loader.

Emotion control: `style_prompt`, and it is NOT the `instructions` field
----------------------------------------------------------------------
This is the load-bearing finding for this engine and it corrects the scoping
note's expectation. `CosyVoice3Adapter.build()` calls
`_build_cosyvoice3_prompt()`, which reads `request.input` and
`request.ref_text` and NOTHING else (`serving_speech.py:2718-2757`).
**`request.instructions` is never read on the CosyVoice 3 path.** Sending it
is silently a no-op.

Upstream's `inference_instruct2(tts_text, instruct_text, prompt_speech_16k)`
puts `instruct_text + "<|endofprompt|>"` into the *prompt-text* slot, in front
of the target text, keeping the prompt *audio* for the voice. vLLM-Omni
preserves exactly that shape through `ref_text`:

  * `serving_speech.py:2737-2739` -- the server prepends its own
    `"You are a helpful assistant.<|endofprompt|>"` wrapper ONLY when the
    caller's `ref_text` does not already contain `<|endofprompt|>`;
  * `cosyvoice3.py:277-290` -- the prompt-text tokens are concatenated in
    front of the target-text tokens (`concat_text_with_prompt_ids`);
  * `configs/cosyvoice3.py:31` -- `allowed_special = "all"`, so the control
    tokens survive tokenisation.

So:

  neutral item   ref_text = the reference transcript
                 -> "You are a helpful assistant.<|endofprompt|>" + transcript
                 -> the plain zero-shot clone path.
  emotive item   ref_text = "<instruct><|endofprompt|>" + the transcript
                 -> no wrapper, instruct in front of the prompt text
                 -> the style applies and the utterance stays whole.

**Why the transcript is kept, when upstream drops it.** Upstream's
`frontend_instruct2` puts the instruct in the prompt-text slot *and deletes*
`llm_prompt_speech_token` in the same breath, so the talker never sees a
prompt text that fails to describe its prompt speech. vLLM-Omni does the
first and not the second. Sending the instruct *instead of* the transcript
therefore leaves the LM with a mismatch, and it ends the utterance early:
measured on the same sentence and the same server, three runs each,

    ref_text = instruct only          1.52 s, 1.32 s, 1.68 s  <- truncated
    ref_text = transcript (zero-shot) 5.40 s, 5.60 s
    ref_text = instruct + transcript  5.84 s, 6.88 s, 6.84 s

against a reference of about 5.5 s of speech. So `instruct_mode` defaults to
`"prefix"` (instruct **in front of** the transcript);
`--adapter-opt instruct_mode=replace` reproduces upstream's literal shape and
its truncation. `bench/05/engines/cosyvoice/BUILD.md` §7 has the raw numbers.

One thing this does NOT settle: the instruct path renders about 12 dB hotter
than the neutral path and clipped at full scale in 5 of 6 emotive renders
(BUILD.md §7), and the engine does not normalise its output level at all —
the same sentence came back at -22.2, -37.7 and -20.2 dBFS on three
consecutive generations. Level-normalise the listening set per item, or the
ranking measures gain.

Native inline markers are the second mechanism, and they are a CLOSED set:
`model_executor/models/cosyvoice3/tokenizer.py:53-100` adds them as tokenizer
special tokens. The non-phoneme ones are

    [breath] [noise] [laughter] [cough] [clucking] [accent] [quick_breath]
    [hissing] [sigh] [vocalized-noise] [lipsmack] [mn]
    <strong>...</strong>  <laughter>...</laughter>

(the rest of the list is ARPAbet phoneme tokens, `[AA]` ... `[Z]`, plus
`<|im_start|>`, `<|im_end|>`, `<|endofprompt|>`, `<|endofsystem|>`). Anything
NOT in that set that is left in `input` is ordinary text and will be **spoken
aloud** -- which is why every unmatched tag is moved to the instruct string
and removed from the text.

This also settles `bench/05/scoping.md` sec 9 open question 9: the exhaustive
marker list was read, and it contains `[sigh]`. The scoping note mapped the
manifest's `sighs` tag to `[breath]` as the "nearest native marker"; `[sigh]`
is exact and is used instead.

The tag mapping
---------------
One string per manifest tag, chosen once, never per item (README-adapters.md,
rule 5). `tag_map()` returns the whole table it used, so the Part C
emotion-control column is built from the record and not from this docstring.

    manifest tag        mechanism              value sent
    ------------------  ---------------------  --------------------------------
    happy               instruct (ref_text)    "Speak happily, warm and bright."
    super happy         instruct (ref_text)    "Speak with bright, delighted joy."
    excited             instruct (ref_text)    "Speak excitedly, energetic and quick."
    very curious        instruct (ref_text)    "Speak with strong curiosity, questioning and interested."
    thoughtful          instruct (ref_text)    "Speak thoughtfully, considered and unhurried."
    very affectionate   instruct (ref_text)    "Speak with warm affection, gentle and fond."
    sad                 instruct (ref_text)    "Speak sadly, subdued."
    very sad            instruct (ref_text)    "Speak with deep sadness, quiet and heavy."
    shocked             instruct (ref_text)    "Sound shocked and startled."
    angry               instruct (ref_text)    "Speak angrily, firm and sharp."
    whisper             instruct (ref_text)    "Whisper softly."
    laughing            native inline marker   [laughter]   (in place, in `input`)
    sighs               native inline marker   [sigh]       (in place, in `input`)
    long pause          adapter-side silence   [pause:350ms] marker; the text is
                                               split there, the two halves are
                                               synthesised as separate requests
                                               and 350 ms of digital silence is
                                               emitted between them. Nothing is
                                               sent to the engine.

`dramatic vs subtle` is carried by the manifest tag itself ("sad" vs "very
sad", "happy" vs "super happy", "curious" vs "very curious"): each register
has its own row above, so it is two instruct phrasings, exactly as
`scoping.md` sec 6 prescribes. Aliases for the RRRobot tags the manifest does
not currently use (`surprised`, `sleepy`, `calm`, `confused`, `very angry`,
`chuckle`, `sigh`, `pause`, `short pause`, `laugh`) are in `TAG_MAP` so a
later manifest needs no code change.

When a sentence carries more than one instruct tag their phrases are joined
with a space in order of appearance; when it carries none, the reference
transcript is used and the item runs on the zero-shot path.

Pauses are free on every engine and must not count against any of them
(`scoping.md` sec 6); the adapter-side silence is the same mechanism RRRobot
uses in production (`cortex/engines/streaming_tts.py:95-96,131-144`) and is
deterministic, unlike a `[pause]` generation the model may or may not honour.
`--adapter-opt pause_ms=0` turns it off and simply drops the tag.

Options (`--adapter-opt k=v`)
----------------------------
    url        http://127.0.0.1:8011   the serve.sh endpoint
    model      FunAudioLLM/Fun-CosyVoice3-0.5B-2512
    voice      hexapod-ref             the uploaded voice name
    ref_wav    bench/05/ref/voice.wav          Ryan's clip (24 kHz, 9.68 s)
    ref_text   bench/05/ref/voice.txt, verbatim
    pause_ms   350                     adapter-side silence for a long pause
                                       (0 disables; the tag is then dropped)
    instruct_mode  prefix              "prefix" = instruct + <|endofprompt|> +
                                       the reference transcript (default, keeps
                                       the utterance whole); "replace" =
                                       instruct only, upstream's literal
                                       inference_instruct2 shape, which
                                       truncates here
    timeout    300.0                   HTTP timeout, seconds
    read_size  65536                   socket read size; the engine's own chunk
                                       boundary is whatever the socket returns
    warmup     true                    one throwaway streaming request in load()
    upload     true                    upload the voice in load() (set false to
                                       reuse a voice already on the server)

The RTF this adapter measures is a **CUDNN_ATTN** number. `serve.sh` sets
`DIFFUSION_ATTENTION_BACKEND=TORCH_SDPA`, but on sm_121 vLLM-Omni's platform
default selector resolves `CUDNN_ATTN` before that variable is ever consulted,
with the variable set and unset alike — so the scoping note's fa3-fwd hazard
never fires and the "SDPA" label would be wrong. BUILD.md §5 has the verbatim
log lines. Quiet-box numbers were TTFA ~0.73 s and RTF ~0.45-0.59; with four
model servers resident and swap exhausted the same request went to 3.8 s.
"""

import json
import os
import queue
import re
import threading
import uuid

from . import base

DEFAULT_URL = "http://127.0.0.1:8011"
DEFAULT_MODEL = "FunAudioLLM/Fun-CosyVoice3-0.5B-2512"
DEFAULT_VOICE = "hexapod-ref"
DEFAULT_PAUSE_MS = 350

_HERE = os.path.dirname(os.path.abspath(__file__))
# Ryan's own cloned-voice reference, which arrived on 2026-09-05 and replaced
# the LibriSpeech stand-in as the default (bench/05/ref/PROVENANCE.md): 24 kHz
# mono PCM16, 9.68 s, sha256 3833d22d...c04ab, the same clip RRRobot uploads
# to Fish s2-pro as the "sohee" speaker. 9.68 s is inside the server's
# 1-30 s _REF_AUDIO_{MIN,MAX}_DURATION window, and the server resolves and
# resamples it itself, so nothing has to be decoded in this process.
# The LibriSpeech stand-in is still here and is one --adapter-opt away:
#   --adapter-opt ref_wav=bench/05/ref/ref-librispeech-5105.wav
#   --adapter-opt ref_text="to the surprise of all and especially of ..."
DEFAULT_REF_WAV = os.path.join(_HERE, "..", "ref", "voice.wav")
DEFAULT_REF_TXT = os.path.join(_HERE, "..", "ref", "voice.txt")

# bench/05/ref/voice.txt, verbatim. Read from the file at import time is
# tempting; it is inlined instead so a run records the exact string it sent
# even if the file later changes.
DEFAULT_REF_TEXT = (
    "Hello there. I'm your robot assistant, and I'm glad to be here with "
    "you today. Let me know what you'd like to do, and I'll do my best to "
    "help."
)

# LibriSpeech test-clean 5105-28241-0015, the Part A stand-in, kept so the
# stand-in column can be reproduced with one --adapter-opt.
LIBRISPEECH_REF_WAV = os.path.join(_HERE, "..", "ref",
                                   "ref-librispeech-5105.wav")
LIBRISPEECH_REF_TEXT = (
    "to the surprise of all and especially of lieutenant procope the line "
    "indicated a bottom at a nearly uniform depth of from four to five "
    "fathoms and although the sounding was persevered with continuously for "
    "more than two hours over a considerable area the differences of level "
    "were insignificant not corresponding in any degree to what would be "
    "expected over the site of a city that had been terraced like the seats "
    "of an amphitheater."
)

# The prompt-text terminator. Present in ref_text => the server does NOT
# prepend "You are a helpful assistant." and the string in front of it lands
# in the prompt-text slot, which is upstream's inference_instruct2 shape.
ENDOFPROMPT = "<|endofprompt|>"

# The non-phoneme native markers CosyVoice3Tokenizer adds as special tokens
# (model_executor/models/cosyvoice3/tokenizer.py:53-100). Only these survive
# in `input` as control; anything else is read out loud.
NATIVE_MARKERS = frozenset({
    "[breath]", "[noise]", "[laughter]", "[cough]", "[clucking]", "[accent]",
    "[quick_breath]", "[hissing]", "[sigh]", "[vocalized-noise]",
    "[lipsmack]", "[mn]",
})

# The one mapping table. Values are ("native", marker) | ("instruct", phrase)
# | ("pause", milliseconds). Chosen once; do NOT hand-tune per item.
TAG_MAP = {
    # -- instruct text, one phrasing per (emotion, register) ---------------
    "happy":             ("instruct", "Speak happily, warm and bright."),
    "super happy":       ("instruct", "Speak with bright, delighted joy."),
    "excited":           ("instruct", "Speak excitedly, energetic and quick."),
    "very excited":      ("instruct", "Speak with high excitement, fast and eager."),
    "curious":           ("instruct", "Speak curiously, questioning."),
    "very curious":      ("instruct", "Speak with strong curiosity, questioning and interested."),
    "thoughtful":        ("instruct", "Speak thoughtfully, considered and unhurried."),
    "affectionate":      ("instruct", "Speak affectionately, gentle and fond."),
    "very affectionate": ("instruct", "Speak with warm affection, gentle and fond."),
    "sad":               ("instruct", "Speak sadly, subdued."),
    "very sad":          ("instruct", "Speak with deep sadness, quiet and heavy."),
    "surprised":         ("instruct", "Sound surprised."),
    "shocked":           ("instruct", "Sound shocked and startled."),
    "angry":             ("instruct", "Speak angrily, firm and sharp."),
    "very angry":        ("instruct", "Speak with strong anger, hard and clipped."),
    "whisper":           ("instruct", "Whisper softly."),
    "whispers":          ("instruct", "Whisper softly."),
    "sleepy":            ("instruct", "Speak sleepily, slow and drowsy."),
    "very sleepy":       ("instruct", "Speak very sleepily, slurred and slow."),
    "calm":              ("instruct", "Speak calmly and evenly."),
    "confused":          ("instruct", "Sound confused and uncertain."),
    "very confused":     ("instruct", "Sound very confused and lost."),
    "intensely focused": ("instruct", "Speak with tight, focused intensity."),
    # -- native inline markers, left in the text where they stand ----------
    "laughing":     ("native", "[laughter]"),
    "laugh":        ("native", "[laughter]"),
    "laughter":     ("native", "[laughter]"),
    "chuckle":      ("native", "[laughter]"),
    "chuckling":    ("native", "[laughter]"),
    "sighs":        ("native", "[sigh]"),
    "sigh":         ("native", "[sigh]"),
    "exhale":       ("native", "[breath]"),
    "inhale":       ("native", "[breath]"),
    "breath":       ("native", "[breath]"),
    "clearing throat": ("native", "[cough]"),
    # -- adapter-side silence ----------------------------------------------
    "long pause":   ("pause", 350),
    "pause":        ("pause", 250),
    "short pause":  ("pause", 150),
}

# One inline tag in any of the manifest's bracket styles, body captured. Kept
# in step with base._TAG_RE.
_TAG_ANY = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]|\{([^{}]*)\}|<([^<>]*)>")

# The marker map_text() leaves in the returned string where the adapter will
# insert silence. It never reaches the engine: feed_text() splits on it.
_PAUSE_MARK = re.compile(r"\[pause:(\d+)ms\]")


def _lookup(body):
    """(kind, value) for one tag body, or None if this engine has no control."""
    return TAG_MAP.get((body or "").strip().lower())


def plan_sentence(text):
    """Map one sentence. Returns (mapped_text, instructs, notes).

    `mapped_text` keeps native markers in place, carries `[pause:Nms]` where
    the adapter will insert silence, and has every instruct tag REMOVED --
    leaving one in would have the model read it aloud.
    """
    instructs = []
    notes = []

    def sub(m):
        body = next((g for g in m.groups() if g is not None), "")
        raw = m.group(0)
        hit = _lookup(body)
        if hit is None:
            notes.append({"tag": raw, "mechanism": "none",
                          "note": "no CosyVoice 3 control; stripped"})
            return " "
        kind, value = hit
        if kind == "native":
            notes.append({"tag": raw, "mechanism": "native_marker",
                          "value": value})
            return " %s " % value
        if kind == "pause":
            notes.append({"tag": raw, "mechanism": "adapter_silence",
                          "value": "%d ms" % value})
            return " [pause:%dms] " % value
        if value not in instructs:
            instructs.append(value)
        notes.append({"tag": raw, "mechanism": "instruct", "value": value})
        return " "

    out = " ".join(_TAG_ANY.sub(sub, text or "").split())
    # " ," and " ." left by a removed tag read badly and change the pacing.
    out = re.sub(r"\s+([,.!?;:])", r"\1", out)
    return out, instructs, notes


class CosyVoice3Adapter(base.Adapter):
    """One streaming HTTP request per pause-free segment, on a worker thread."""

    name = "cosyvoice"
    streaming = True
    native_rate = 24000          # config.sample_rate; confirmed in load()
    emotion_control = "style_prompt"
    version = None               # filled in by load()

    def __init__(self, **opts):
        super().__init__(**opts)
        self.url = str(opts.get("url", DEFAULT_URL)).rstrip("/")
        self.model = str(opts.get("model", DEFAULT_MODEL))
        self.voice = str(opts.get("voice", DEFAULT_VOICE))
        self.ref_wav = os.path.abspath(str(opts.get("ref_wav", DEFAULT_REF_WAV)))
        self.ref_text = str(opts.get("ref_text", DEFAULT_REF_TEXT))
        self.timeout = float(opts.get("timeout", 300.0))
        self.read_size = int(opts.get("read_size", 1 << 16))
        self.pause_ms = int(opts.get("pause_ms", DEFAULT_PAUSE_MS))
        self.warmup = bool(opts.get("warmup", True))
        self.upload = bool(opts.get("upload", True))
        self.instruct_mode = str(opts.get("instruct_mode", "prefix")).lower()
        if self.instruct_mode not in ("prefix", "replace"):
            raise ValueError("instruct_mode must be 'prefix' or 'replace', "
                             "got %r" % self.instruct_mode)

        self._out = []
        self._lock = threading.Lock()
        self._q = None
        self._worker = None
        self._item = None
        self._plan = []          # per-sentence instructs, in map_text order
        self._plan_i = 0
        self._notes = []
        self._info_extra = {}

    # -- http --------------------------------------------------------------
    def _conn(self):
        import http.client
        import urllib.parse
        u = urllib.parse.urlsplit(self.url)
        return (http.client.HTTPConnection(u.hostname, u.port or 80,
                                           timeout=self.timeout), u.path)

    def _post_json(self, path, body, stream=False):
        conn, base_path = self._conn()
        payload = json.dumps(body).encode()
        conn.request("POST", base_path + path, body=payload,
                     headers={"Content-Type": "application/json",
                              "Accept": "*/*"})
        resp = conn.getresponse()
        if resp.status != 200:
            detail = resp.read()[:2000].decode("utf-8", "replace")
            conn.close()
            raise RuntimeError("POST %s -> %d %s: %s"
                               % (path, resp.status, resp.reason, detail))
        if stream:
            return conn, resp
        data = resp.read()
        conn.close()
        return data

    def _upload_voice(self):
        """POST /v1/audio/voices, multipart, stdlib only."""
        with open(self.ref_wav, "rb") as f:
            wav = f.read()
        boundary = "----hexapod%s" % uuid.uuid4().hex
        parts = []

        def field(name, value):
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\""
                          "\r\n\r\n%s\r\n" % (boundary, name, value)).encode())

        parts.append(("--%s\r\nContent-Disposition: form-data; "
                      "name=\"audio_sample\"; filename=\"%s\"\r\n"
                      "Content-Type: audio/wav\r\n\r\n"
                      % (boundary, os.path.basename(self.ref_wav))).encode())
        parts.append(wav)
        parts.append(b"\r\n")
        field("name", self.voice)
        field("ref_text", self.ref_text)
        field("consent", "Task 05 bake-off: LibriSpeech test-clean 5105, "
                         "public-domain corpus, local benchmark only.")
        parts.append(("--%s--\r\n" % boundary).encode())
        body = b"".join(parts)

        conn, base_path = self._conn()
        conn.request("POST", base_path + "/v1/audio/voices", body=body,
                     headers={"Content-Type":
                              "multipart/form-data; boundary=%s" % boundary,
                              "Content-Length": str(len(body))})
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        if resp.status != 200:
            raise RuntimeError("POST /v1/audio/voices -> %d %s: %s"
                               % (resp.status, resp.reason,
                                  data[:2000].decode("utf-8", "replace")))
        return json.loads(data.decode())

    def _speech_body(self, text, instructs, stream):
        """The request. `instructs` empty => zero-shot; else instruct2."""
        body = {
            "model": self.model,
            "input": text,
            "voice": self.voice,
        }
        if instructs:
            # ref_text carries <|endofprompt|>, so serving_speech.py:2738 skips
            # its "You are a helpful assistant." wrapper and this string lands
            # in the prompt-text slot.
            #
            # instruct_mode="prefix" (the DEFAULT, and it is not cosmetic --
            # see the docstring and BUILD.md sec 7): the instruct goes IN FRONT
            # OF the reference transcript, so the prompt text still describes
            # the prompt speech tokens the server also sends. "replace" is
            # upstream's literal inference_instruct2 shape, which upstream can
            # afford because it DELETES llm_prompt_speech_token at the same
            # time; vLLM-Omni does not, and the resulting text/speech mismatch
            # truncates the utterance to about a quarter of its length. Measured
            # both ways: sdpa-request.txt.
            pre = " ".join(instructs) + ENDOFPROMPT
            body["ref_text"] = (pre + self.ref_text
                                if self.instruct_mode == "prefix" else pre)
        if stream:
            body["stream"] = True
            body["stream_format"] = "audio"     # raw PCM, not SSE
            body["response_format"] = "pcm"
        else:
            body["response_format"] = "wav"
        return body

    # -- lifecycle ---------------------------------------------------------
    def load(self):
        """Upload the reference voice, read the native rate, warm the JIT.

        All outside the measured window on purpose: the first request into a
        cold vLLM-Omni pipeline pays a one-time Triton/flow warm-up, and the
        first request for a given voice pays the three ONNX sessions that
        populate the server's speaker cache. An item that carries either is
        not measuring the engine.
        """
        info = {}
        conn, base_path = self._conn()
        conn.request("GET", base_path + "/v1/models")
        resp = conn.getresponse()
        models = resp.read()
        conn.close()
        if resp.status == 200:
            try:
                ids = [m.get("id") for m in json.loads(models).get("data", [])]
                info["served_models"] = ids
                if ids and self.model not in ids:
                    self.model = ids[0]
            except Exception:
                pass

        if self.upload:
            info["voice"] = self._upload_voice()

        # native rate, from the engine's own WAV header
        wav = self._post_json("/v1/audio/speech",
                              self._speech_body("Reference check.", [],
                                                stream=False))
        pcm, rate = base.pcm_from_wav_bytes(wav)
        self.native_rate = int(rate)
        info["native_rate"] = self.native_rate
        info["probe_wav_bytes"] = len(wav)

        if self.warmup:
            # warm both paths: zero-shot and instruct2 build different prompts
            for instructs in ([], ["Speak happily, warm and bright."]):
                conn, resp = self._post_json(
                    "/v1/audio/speech",
                    self._speech_body("Warming up.", instructs, stream=True),
                    stream=True)
                n = 0
                while True:
                    b = resp.read1(self.read_size)
                    if not b:
                        break
                    n += len(b)
                conn.close()
                info.setdefault("warmup_pcm_bytes", []).append(n)

        type(self).version = ("vllm-omni 0.28.0 / %s "
                              "(diffusion attn: CUDNN_ATTN, platform default "
                              "on sm_121)" % self.model)
        self.version = type(self).version
        self._info_extra = info
        return info

    def open(self, item=None):
        # NB: the harness calls tag_map() and every map_text() BEFORE open()
        # (tts_feed.py:560-586), so the per-sentence plan built there must
        # survive this call. Only the output queue and the threads reset here.
        self._item = item or {}
        with self._lock:
            self._out = []
        self._ensure_worker()
        while True:                      # drop anything an errored item left
            try:
                self._q.get_nowait()
            except queue.Empty:
                break

    def _ensure_worker(self):
        """One worker, one queue, strictly in order.

        The first version of this adapter started a thread per sentence. When
        sentence k is still streaming as sentence k+1 is sent -- which happens
        whenever RTF approaches 1 -- their chunks interleave in `_out` and the
        assembled listening WAV weaves the two sentences together. It was
        measured doing exactly that on the Fish baseline (item 06: chunk order
        s0 x12, s1 x8, s0 x3, s1 x4, ...; 14 insertions in the round-trip
        transcript). Audio cannot be played out of order, so serialising is
        also what a gateway has to do; `qwen3_tts.py` is built the same way.
        """
        if self._worker is None or not self._worker.is_alive():
            self._q = queue.Queue()
            self._worker = threading.Thread(target=self._run, daemon=True,
                                            name="cosyvoice-synth")
            self._worker.start()

    def _run(self):
        while True:
            job = self._q.get()
            if job is None:
                return
            text, instructs, is_final = job
            self._synth(text, instructs, is_final)

    def feed_text(self, text_piece, is_final):
        """Queue this sentence and return at once."""
        instructs = []
        if self._plan_i < len(self._plan):
            instructs = self._plan[self._plan_i]
        self._plan_i += 1
        self._ensure_worker()
        self._q.put((text_piece or "", instructs, bool(is_final)))

    def _silence(self, ms):
        return b"\x00" * (2 * int(self.native_rate * ms / 1000.0))

    def _stream_one(self, text, instructs):
        conn, resp = self._post_json(
            "/v1/audio/speech",
            self._speech_body(text, instructs, stream=True), stream=True)
        try:
            # A socket read is not a sample boundary: `response_format="pcm"`
            # is one continuous PCM16 stream and read1() can split a 2-byte
            # sample across two reads. The harness treats each chunk as whole
            # samples and DROPS a trailing odd byte (tts_feed.py:497), which
            # shifts the rest of the utterance by one byte and turns it into
            # full-scale noise. Carry the odd byte over instead.
            carry = b""
            while True:
                chunk = resp.read1(self.read_size)
                if not chunk:
                    break
                if carry:
                    chunk = carry + chunk
                    carry = b""
                if len(chunk) % 2:
                    carry = chunk[-1:]
                    chunk = chunk[:-1]
                    if not chunk:
                        continue
                # stamped in the thread that received it, as base.py asks
                with self._lock:
                    self._out.append({"type": "audio", "pcm": chunk,
                                      "sample_rate": self.native_rate,
                                      "wall_s": base.now(),
                                      "sentence": text})
        finally:
            conn.close()

    def _synth(self, text, instructs, is_final):
        try:
            # split on the adapter-side pause markers; each side is its own
            # request and the silence goes in between, in order.
            parts = _PAUSE_MARK.split(text)
            # parts = [seg, ms, seg, ms, seg, ...]
            for k, part in enumerate(parts):
                if k % 2 == 1:                       # a pause width
                    ms = int(part)
                    if self.pause_ms > 0 and ms > 0:
                        with self._lock:
                            self._out.append(
                                {"type": "audio",
                                 "pcm": self._silence(ms),
                                 "sample_rate": self.native_rate,
                                 "wall_s": base.now(),
                                 "adapter_silence_ms": ms})
                    continue
                seg = part.strip()
                if seg:
                    self._stream_one(seg, instructs)
        except Exception as e:
            with self._lock:
                self._out.append({"type": "error", "wall_s": base.now(),
                                  "error": "%s: %s" % (type(e).__name__, e)})
        finally:
            if is_final:
                with self._lock:
                    self._out.append({"type": "done", "wall_s": base.now()})

    def events(self):
        with self._lock:
            out, self._out = self._out, []
        for e in out:
            if e.get("type") == "error":
                raise RuntimeError(e["error"])
        return iter(out)

    def close(self):
        with self._lock:
            self._out = []
        self._item = None

    def shutdown(self):
        if self._q is not None:
            self._q.put(None)
        if self._worker is not None:
            self._worker.join(timeout=10.0)
        self._worker = None

    # -- text and tags -----------------------------------------------------
    def map_text(self, text, item=None):
        mapped, instructs, notes = plan_sentence(text)
        if self.pause_ms <= 0:
            mapped = " ".join(_PAUSE_MARK.sub(" ", mapped).split())
        self._plan.append(instructs)
        self._notes.extend(notes)
        return mapped

    def tag_map(self, tags):
        """Called once per item, BEFORE map_text (tts_feed.py:560)."""
        # reset the per-item plan here, not in open(): open() runs after every
        # map_text() call for this item.
        self._plan = []
        self._plan_i = 0
        self._notes = []

        bodies = [t.strip() for t in (tags or "").split(",") if t.strip()]
        applied, native, pauses, dropped, instructs = [], [], [], [], []
        for b in bodies:
            hit = _lookup(b)
            if hit is None:
                dropped.append(b)
                continue
            kind, value = hit
            if kind == "native":
                native.append("%s -> %s" % (b, value))
            elif kind == "pause":
                pauses.append("%s -> %d ms adapter-side silence"
                              % (b, value if self.pause_ms > 0 else 0))
            else:
                instructs.append(value)
                applied.append("%s -> instruct %r" % (b, value))
        return {
            "control": "style_prompt",
            "tags": tags,
            "applied": applied + native + pauses,
            "dropped": dropped,
            "instruct": (" ".join(instructs) + ENDOFPROMPT) if instructs else None,
            "mechanism": (
                "Instruct text goes in `ref_text` terminated by "
                "<|endofprompt|>, which makes vLLM-Omni skip its "
                "\"You are a helpful assistant.\" prompt-text wrapper "
                "(serving_speech.py:2738) and reproduces upstream "
                "inference_instruct2. The OpenAI `instructions` field is NOT "
                "used: CosyVoice3's builder never reads it "
                "(serving_speech.py:2718-2757). Native markers ([laughter], "
                "[sigh], [breath], ...) stay inline in `input`; they are "
                "tokenizer special tokens (tokenizer.py:53-100). Pauses are "
                "adapter-side silence and are sent to no one. Every tag with "
                "no mapping is stripped, because CosyVoice 3 would read it "
                "aloud."
            ),
            "table": {k: list(v) for k, v in TAG_MAP.items()},
            "per_sentence": self._notes,
        }


def build(**opts):
    return CosyVoice3Adapter(**opts)
