"""Task 05 Part C, PICK B: Qwen3-TTS 12 Hz 1.7B Base on vLLM-Omni.

The server is `bench/05/engines/qwen3_tts/serve.sh`, which must already be
running (default http://127.0.0.1:8012). Build notes, versions, memory, the
fa3-fwd outcome and every failure verbatim: `bench/05/engines/qwen3_tts/BUILD.md`.
Why this engine was picked: `bench/05/scoping.md` §0, §4 (PICK B) and §5.4.

What this adapter talks to
--------------------------
vLLM-Omni 0.28.0's OpenAI-compatible `POST /v1/audio/speech`, the same
endpoint and the same request family as the Fish baseline
(`adapters/fish_omni.py`), which is why the scoping picked two models on this
one runtime. Two request shapes:

  stream=true, stream_format="audio", response_format="pcm"
      raw PCM16 mono little-endian, no header, one write per Code2Wav chunk.
      This is the measured path. `stream=true` ALONE is not it: in
      vllm-omni 0.28.0 a bare `stream` selects SSE `speech.audio.*` events
      (`entrypoints/openai/protocol/audio.py:88-100`), so `stream_format`
      has to be explicit.

  stream=false, response_format="wav"
      one RIFF WAV. Used once in `load()` to read the engine's native rate
      out of the header rather than trusting the config default, and to
      settle the `language` field before the clock starts.

Streaming granularity — the reason this engine is in the bake-off
-----------------------------------------------------------------
The shipped `vllm_omni/deploy/qwen3_tts.yaml` sets
`initial_codec_chunk_frames: 1` on a **12 Hz** codec, i.e. a first audio
chunk of ~83 ms, against Fish's 4 frames on a ~21 Hz codec (~190 ms) and
RRRobot's 8 (~380 ms). Steady state is `codec_chunk_frames: 25` (~2.08 s).
That 1 -> 25 step is a real cliff and the YAML ships two opt-in remedies for
it: a fixed `codec_chunk_ramp` and `codec_chunk_adaptive`, which sizes
chunks from live buffer-depth feedback. `serve.sh ADAPTIVE=1` turns the
adaptive one on; it is a **separate row**, never the headline number.

Note the interaction, because it is silent: when either ramp is enabled it
"overrides initial_codec_chunk_frames (including the per-request API field)"
(the YAML's own comment). So with `ADAPTIVE=1` the `initial_codec_chunk_frames`
option below is inert, and a run must say which server config it was against.

Voice cloning
-------------
`task_type: "Base"` + `ref_audio` + `ref_text`, set **explicitly** on every
request. The scoping's warning (§5.4) is the reason: `Qwen3TTSAdapter.validate`
infers a task type when it is absent and the default is `"CustomVoice"`
(`serving_speech.py:2484`), which is the built-in-speaker mode
(`vivian, ryan, aiden`) and not cloning at all. On a `-CustomVoice` checkpoint
that would silently return a built-in voice and quietly invalidate the whole
clone-similarity column without ever erroring.

`ref_audio` takes a URL, a `data:` base64 URL or a `file://` URI
(`serving_speech.py:1332-1339`). This adapter sends `file://` at an absolute
path: the clip is local, the server is local, and it keeps a 932 KB base64
blob off every request. The server resolves and caches it by content
(`ref_audio_cache_key` / the resolved-artifact path in
`_build_qwen3_tts_request`), so only the first request pays for the decode --
and `load()` spends that first request outside the measured window.

`ref_text` is mandatory whenever `ref_audio` is set unless
`x_vector_only_mode` is on, and the transcript is what makes this in-context
cloning rather than x-vector-only.

The reference is **`bench/05/ref/voice.wav`** -- Ryan's own cloned-voice clip,
which arrived mid-task on 2026-09-05 (`bench/05/ref/PROVENANCE.md`): 24 kHz
mono PCM16, 9.68 s, the clip the RRRobot stack uploads to Fish s2-pro as the
"sohee" speaker. `ref_text` is read from `bench/05/ref/voice.txt` at build
time so the transcript cannot drift from the file. The LibriSpeech stand-in
Part A used before it arrived is still reachable through `--adapter-opt
ref_wav=` / `ref_text_file=`, for repeating a run against the column it was
measured with:

    --adapter-opt ref_wav=bench/05/ref/ref-librispeech-5105.wav \\
    --adapter-opt ref_text_file=bench/05/ref/ref-librispeech-5105.txt

**No adapter-side resampling.** README-adapters.md warns that a client which
opens the clip through `torchaudio.load` or `librosa.load` will fail on this
box, and there is no ffmpeg -- but that is not this path. vLLM-Omni resolves
`ref_audio` server-side to `(waveform, sample_rate)`
(`serving_speech.py:1875` `_resolve_ref_audio`) and the Qwen3-TTS tokeniser
resamples it to the model's own feature-extractor rate itself
(`models/qwen3_tts/qwen3_tts_tokenizer.py:170-200`: "List of float32
waveforms resampled to model input SR"). So 24 kHz and 16 kHz clips are both
accepted as they are, and the adapter must not pre-resample -- doing so would
add a second resample the engine never asked for. 9.68 s is under the 10-30 s
that Fish's card recommends; Qwen3-TTS states no minimum, and the clip is the
one Ryan chose, so it goes in unchanged and the length is recorded.

Emotion control
---------------
`emotion_control = "style_prompt"`. Qwen3-TTS has no inline tag vocabulary:
control is the `instructions` field, which vLLM-Omni maps to the model's
`instruct` (`serving_speech.py:2547-2550`), tokenised as
`<|im_start|>user\\n{instruct}<|im_end|>\\n` and concatenated in front of the
talker prompt (`models/qwen3_tts/prompt_embeds_builder.py:77-78, 972-979,
1435-1436`). Cap is 500 characters (`qwen3_tts/pipeline.py:54`).

So `map_text()` **strips every tag** -- an inline `[super happy]` left in
`input` would be read out loud -- and the tag becomes a style instruction on
the same request. `tag_map()` records exactly which string was used.

The tag -> instruction table is `TAG_INSTRUCTIONS` below and is also printed
in BUILD.md. It is fixed, one string per (tag, register) pair, chosen once:
per-item hand-tuning would give a nicer listening set and a worthless
comparison (`scoping.md` §6 rule 5). A tag that is not in the table is
**derived**, not dropped -- it goes in as `sound <tag>`, because Qwen3-TTS
takes free-form natural language -- and `tag_map()` marks it `derived` so the
results table can tell the two apart.

Pauses are adapter-side silence, not an instruction. `scoping.md` §6 makes
this explicit: RRRobot never implemented pause as a Fish tag either
(`streaming_tts.py:95-96,131-144`), it is adapter-side silence, so it is free
on every engine and must not count for or against any of them. A sentence
carrying `[long pause]` is therefore split at the tag into two requests with
`pause_ms` of PCM16 silence emitted between them. The silence is emitted as
a normal audio chunk, so it feeds the playback buffer and is not counted as
an underrun -- which is correct: a deliberate pause is not a dropout.

Ordering
--------
One worker thread, one queue, strictly in order. `feed_text()` enqueues and
returns immediately (the contract requires it to return fast), and sentence
k+1 is not sent until sentence k has finished streaming. That is what a
gateway feeding a speaker must do -- audio cannot be played out of order --
and it keeps the assembled listening WAV in the manifest's word order.

Options (`--adapter-opt k=v`), with defaults
--------------------------------------------
  url=http://127.0.0.1:8012      the serve.sh port
  model=Qwen/Qwen3-TTS-12Hz-1.7B-Base
  ref_wav=bench/05/ref/voice.wav          Ryan's clip (PROVENANCE.md)
  ref_text_file=bench/05/ref/voice.txt    read at build time
  ref_text=<inline; overrides ref_text_file>
  language=English               probed in load(); falls back to the
                                 server default ("Auto") if rejected
  initial_codec_chunk_frames=0   0 = do not send the field, i.e. use the
                                 server's shipped value (1). Inert when the
                                 server runs with ADAPTIVE=1.
  pause_ms=400                   a bare [pause]
  long_pause_ms=700              [long pause]
  short_pause_ms=250             [short pause]
  seed=0                         0 = unset; any other value is sent as
                                 `seed` for reproducible synthesis
  timeout=300.0                  HTTP timeout, seconds
  warmup=true                    one throwaway streaming request in load()
"""

import json
import os
import re
import threading

from . import base

try:
    import queue
except ImportError:                                   # pragma: no cover
    queue = None

DEFAULT_URL = "http://127.0.0.1:8012"
DEFAULT_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
MODEL_REVISION = "fd4b254389122332181a7c3db7f27e918eec64e3"
TOKENIZER_REPO = "Qwen/Qwen3-TTS-Tokenizer-12Hz"
TOKENIZER_REVISION = "7dd38ad4e9bad454aae9cd937d0cd577604fe229"

_HERE = os.path.dirname(os.path.abspath(__file__))
_REF_DIR = os.path.join(_HERE, "..", "ref")

# Ryan's own cloned-voice reference, which arrived mid-task on 2026-09-05 and
# is the reference every engine clones (bench/05/ref/PROVENANCE.md): the clip
# the RRRobot stack uploads to Fish s2-pro as the "sohee" speaker, copied
# unchanged from RRRobot `cortex/engines/fish-s2/ref/`. 24 kHz mono PCM16,
# 9.68 s, sha256 3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab.
DEFAULT_REF_WAV = os.path.join(_REF_DIR, "voice.wav")
DEFAULT_REF_TEXT_FILE = os.path.join(_REF_DIR, "voice.txt")

# The LibriSpeech stand-in that Part A used before Ryan's clip arrived. Kept
# so a run can be repeated against it with
#   --adapter-opt ref_wav=bench/05/ref/ref-librispeech-5105.wav
#   --adapter-opt ref_text="<LIBRISPEECH_REF_TEXT>"
# It is 16 kHz where Ryan's is 24 kHz; neither needs resampling here, see below.
LIBRISPEECH_REF_WAV = os.path.join(_REF_DIR, "ref-librispeech-5105.wav")
LIBRISPEECH_REF_TEXT = (
    "to the surprise of all and especially of lieutenant procope the line "
    "indicated a bottom at a nearly uniform depth of from four to five "
    "fathoms and although the sounding was persevered with continuously for "
    "more than two hours over a considerable area the differences of level "
    "were insignificant not corresponding in any degree to what would be "
    "expected over the site of a city that had been terraced like the seats "
    "of an amphitheater."
)

# Fallback only: the adapter reads bench/05/ref/voice.txt at build time so the
# transcript cannot drift from the file Ryan supplied. This copy is what it
# falls back to if the file is unreadable, and the two must agree.
_VOICE_TXT_FALLBACK = (
    "Hello there. I'm your robot assistant, and I'm glad to be here with you "
    "today. Let me know what you'd like to do, and I'll do my best to help."
)


def _read_ref_text(path):
    """The transcript beside the clip. Falls back only for the default file."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            t = " ".join(f.read().split())
        if t:
            return t
    except OSError:
        if os.path.abspath(path) != os.path.abspath(DEFAULT_REF_TEXT_FILE):
            raise
    return _VOICE_TXT_FALLBACK

# vLLM-Omni caps `instructions` at 500 characters for this model
# (models/qwen3_tts/pipeline.py:54 -> tts_args.max_instructions_length).
MAX_INSTRUCTIONS = 500

# One inline tag in any of the manifest's bracket styles, body captured.
# Kept in step with base._TAG_RE.
_TAG_ANY = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]|\{([^{}]*)\}|<([^<>]*)>")


# ---------------------------------------------------------------------------
# The tag -> instruction table.
#
# Fish s2-pro takes these as free-form inline `[tags]`. Qwen3-TTS has no
# inline vocabulary at all, so each one becomes a natural-language style
# instruction on the `instructions` field of the same request.
#
# Fixed, one string per (tag, register) pair, written once. The base
# phrasings for joy / sadness / surprise / whisper / laugh / sigh / excited /
# anger are the ones scoping.md §6 specifies for this engine; the dramatic
# registers ("very sad", "super happy", "shocked") and the four tags the
# manifest uses that §6's row headings do not cover ("thoughtful",
# "very affectionate", "very curious", "sighs") are extended here in the same
# voice and are marked `table` all the same, because they are equally fixed.
#
# Keys are matched case-insensitively on the tag body with whitespace
# collapsed. Pause tags are NOT here: they are adapter-side silence.
# ---------------------------------------------------------------------------
TAG_INSTRUCTIONS = {
    # joy
    "happy":             "speak happily, warm and bright",
    "super happy":       "speak with bright, delighted happiness, energetic and warm",
    # sadness
    "sad":               "speak sadly, subdued",
    "very sad":          "speak with deep sadness, heavy and quiet",
    # surprise
    "surprised":         "sound surprised",
    "shocked":           "sound shocked and startled, urgent",
    # whisper
    "whisper":           "whisper softly",
    "whispers":          "whisper softly",
    # laugh
    "laughing":          "laughing",
    "chuckle":           "laughing lightly",
    # sigh
    "sighs":             "sighing, weary",
    "sigh":              "sighing, weary",
    "exhale":            "sighing, weary",
    # excitement
    "excited":           "excited, energetic",
    "excited tone":      "excited, energetic",
    # anger
    "angry":             "speak angrily, firm and clipped",
    "very angry":        "speak with sharp anger, hard and clipped",
    # the rest of the manifest's vocabulary
    "thoughtful":        "speak thoughtfully, considered and unhurried",
    "very affectionate": "speak warmly and affectionately, gentle and close",
    "very curious":      "sound curious and inquisitive",
    "curious":           "sound curious and inquisitive",
}

# Pause tags -> the opts key holding their silence duration in milliseconds.
PAUSE_TAGS = {
    "pause":       "pause_ms",
    "short pause": "short_pause_ms",
    "long pause":  "long_pause_ms",
    "break":       "pause_ms",
}


def _norm_tag(body):
    return " ".join((body or "").lower().split())


class Qwen3TTSAdapter(base.Adapter):
    """One ordered streaming POST per sentence segment, on one worker thread."""

    name = "qwen3_tts"
    streaming = True
    native_rate = 24000          # config sample_rate; confirmed in load()
    emotion_control = "style_prompt"
    version = None               # filled in by load()

    def __init__(self, **opts):
        super().__init__(**opts)
        self.url = str(opts.get("url", DEFAULT_URL)).rstrip("/")
        self.model = str(opts.get("model", DEFAULT_MODEL))
        self.ref_wav = os.path.abspath(str(opts.get("ref_wav", DEFAULT_REF_WAV)))
        # ref_text comes from a file beside the clip unless one is given
        # inline; keeping it in the repo is what makes the clone reproducible.
        # Same option names as adapters/fish_omni.py on purpose.
        self.ref_text_file = None
        if "ref_text" in opts:
            self.ref_text = str(opts["ref_text"])
        else:
            self.ref_text_file = os.path.abspath(
                str(opts.get("ref_text_file", DEFAULT_REF_TEXT_FILE)))
            self.ref_text = _read_ref_text(self.ref_text_file)
        lang = opts.get("language", "English")
        self.language = None if lang in (None, "", "auto", "Auto") else str(lang)
        self.timeout = float(opts.get("timeout", 300.0))
        self.read_size = int(opts.get("read_size", 1 << 16))
        self.warmup = bool(opts.get("warmup", True))
        self.icc_frames = int(opts.get("initial_codec_chunk_frames", 0) or 0)
        self.seed = int(opts.get("seed", 0) or 0)
        self.pause_ms = {
            "pause_ms": int(opts.get("pause_ms", 400)),
            "short_pause_ms": int(opts.get("short_pause_ms", 250)),
            "long_pause_ms": int(opts.get("long_pause_ms", 700)),
        }

        self._out = []
        self._lock = threading.Lock()
        self._q = None
        self._worker = None
        self._item = None

        # Built by map_text(), consumed by feed_text(). The harness calls
        # tag_map() then every map_text() for the item, and only then open(),
        # so open() must not clear this -- map_text() resets it itself when
        # the item id changes.
        self._plan = []
        self._plan_item = None
        self._fed = 0
        self._notes = []
        self._load_info = {}

    # -- http ---------------------------------------------------------------
    def _conn(self):
        import http.client
        import urllib.parse
        u = urllib.parse.urlsplit(self.url)
        return (http.client.HTTPConnection(u.hostname, u.port or 80,
                                           timeout=self.timeout),
                u.path)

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

    def _speech_body(self, text, stream, instructions=None, language=True):
        """The documented Qwen3-TTS Base-task cloning request.

        `task_type` is always explicit: the adapter's own validate() would
        otherwise default it to "CustomVoice" and silently stop cloning.
        """
        body = {
            "model": self.model,
            "input": text,
            "task_type": "Base",
            "ref_audio": "file://" + self.ref_wav,
            "ref_text": self.ref_text,
        }
        if language and self.language:
            body["language"] = self.language
        if instructions:
            body["instructions"] = instructions[:MAX_INSTRUCTIONS]
        if self.seed:
            body["seed"] = self.seed
        if stream:
            body["stream"] = True
            body["stream_format"] = "audio"     # raw PCM, not SSE
            body["response_format"] = "pcm"
            if self.icc_frames:
                # Inert when the server runs codec_chunk_adaptive / a fixed
                # ramp -- the ramp overrides it, including this API field.
                body["initial_codec_chunk_frames"] = self.icc_frames
        else:
            body["response_format"] = "wav"
        return body

    # -- lifecycle ----------------------------------------------------------
    def load(self):
        """Settle the model id, the language, the native rate; warm the JIT.

        All outside the measured window on purpose. The warm-up matters twice
        over here: the first request pays for decoding and caching the 29 s
        reference clip, and vLLM captures CUDA graphs for the Code2Wav decode
        path on first use.
        """
        info = {"ref_wav": self.ref_wav,
                "model_revision": MODEL_REVISION,
                "tokenizer_repo": TOKENIZER_REPO,
                "tokenizer_revision": TOKENIZER_REVISION}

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

        if not os.path.exists(self.ref_wav):
            raise RuntimeError("reference clip not found: %s" % self.ref_wav)

        # Native rate from the engine's own WAV header, and the language probe
        # in the same request. A rejected language is a recorded fact, not a
        # failure: the server's own default is "Auto".
        try:
            wav = self._post_json(
                "/v1/audio/speech",
                self._speech_body("Reference check.", stream=False))
            info["language"] = self.language or "Auto (server default)"
        except RuntimeError as e:
            if self.language is None or "language" not in str(e).lower():
                raise
            info["language_rejected"] = str(e)[:500]
            self.language = None
            wav = self._post_json(
                "/v1/audio/speech",
                self._speech_body("Reference check.", stream=False))
            info["language"] = "Auto (server default; 'English' was rejected)"

        pcm, rate = base.pcm_from_wav_bytes(wav)
        self.native_rate = int(rate)
        info["native_rate"] = self.native_rate
        info["probe_wav_bytes"] = len(wav)
        info["probe_audio_s"] = round(len(pcm) / float(2 * rate), 3)

        if self.warmup:
            conn, resp = self._post_json(
                "/v1/audio/speech",
                self._speech_body("Warming up.", stream=True,
                                  instructions="speak happily, warm and bright"),
                stream=True)
            n = 0
            try:
                while True:
                    b = resp.read1(self.read_size)
                    if not b:
                        break
                    n += len(b)
            finally:
                conn.close()
            info["warmup_pcm_bytes"] = n

        type(self).version = "vllm-omni 0.28.0 / %s @ %s" % (self.model,
                                                             MODEL_REVISION[:12])
        self.version = type(self).version
        self._load_info = info
        return info

    def _ensure_worker(self):
        if self._worker is None or not self._worker.is_alive():
            self._q = queue.Queue()
            self._worker = threading.Thread(target=self._run, daemon=True,
                                            name="qwen3-tts-synth")
            self._worker.start()

    def open(self, item=None):
        # NOTE: does not touch self._plan. The harness calls map_text() for
        # every sentence of the item BEFORE open() (tts_feed.py:564 then :581).
        self._item = item or {}
        with self._lock:
            self._out = []
        self._fed = 0
        self._ensure_worker()

    def feed_text(self, text_piece, is_final):
        """Enqueue one sentence and return at once."""
        self._ensure_worker()
        k = self._fed
        self._fed += 1
        plan = self._plan[k] if k < len(self._plan) else None
        if plan is None or plan.get("text") != text_piece:
            # map_text() and feed_text() are called once per sentence in the
            # same order, so this should not happen; if it does, honour the
            # text the harness actually handed over and say so.
            plan = {"text": text_piece,
                    "segments": [{"text": text_piece, "silence_ms": 0}],
                    "instructions": None,
                    "resync": True}
        self._q.put((plan, bool(is_final)))

    # -- the worker ---------------------------------------------------------
    def _emit(self, ev):
        with self._lock:
            self._out.append(ev)

    def _run(self):
        while True:
            job = self._q.get()
            if job is None:
                return
            plan, is_final = job
            try:
                for seg in plan["segments"]:
                    text = (seg.get("text") or "").strip()
                    if text:
                        self._stream_one(text, plan.get("instructions"))
                    ms = int(seg.get("silence_ms") or 0)
                    if ms > 0:
                        # A deliberate pause, rendered adapter-side. Emitted as
                        # a normal audio chunk so it feeds the playback buffer
                        # and is not scored as an underrun.
                        n = int(self.native_rate * ms / 1000.0)
                        self._emit({"type": "audio",
                                    "pcm": b"\x00\x00" * n,
                                    "sample_rate": self.native_rate,
                                    "wall_s": base.now(),
                                    "adapter_silence_ms": ms})
            except Exception as e:
                self._emit({"type": "error", "wall_s": base.now(),
                            "error": "%s: %s" % (type(e).__name__, e)})
            finally:
                if is_final:
                    self._emit({"type": "done", "wall_s": base.now()})

    def _stream_one(self, text, instructions):
        conn, resp = self._post_json(
            "/v1/audio/speech",
            self._speech_body(text, stream=True, instructions=instructions),
            stream=True)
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
                # Stamped in the thread that received it, as base.py asks.
                self._emit({"type": "audio", "pcm": chunk,
                            "sample_rate": self.native_rate,
                            "wall_s": base.now(),
                            "sentence": text})
        finally:
            conn.close()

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

    # -- text and tags ------------------------------------------------------
    def _parse(self, text):
        """Split one sentence into segments and collect its style tags.

        Returns (plain_text, segments, style_tags, unknown_tags, pause_tags).
        A segment is {"text": ..., "silence_ms": ...}: the text before a pause
        tag, and the silence that follows it.
        """
        segments = []
        style, unknown, pauses = [], [], []
        buf = []
        pos = 0
        for m in _TAG_ANY.finditer(text or ""):
            buf.append(text[pos:m.start()])
            pos = m.end()
            groups = [g for g in m.groups() if g is not None]
            body = _norm_tag(groups[0] if groups else "")
            if not body:
                continue
            if body in PAUSE_TAGS:
                ms = self.pause_ms[PAUSE_TAGS[body]]
                pauses.append((body, ms))
                segments.append({"text": " ".join("".join(buf).split()),
                                 "silence_ms": ms})
                buf = []
                continue
            if body in TAG_INSTRUCTIONS:
                style.append((body, TAG_INSTRUCTIONS[body], "table"))
            else:
                # Qwen3-TTS takes free-form natural language, so an unlisted
                # tag is derived rather than dropped -- and marked as derived.
                unknown.append(body)
                style.append((body, "sound %s" % body, "derived"))
        buf.append(text[pos:])
        tail = " ".join("".join(buf).split())
        if tail or not segments:
            segments.append({"text": tail, "silence_ms": 0})
        plain = " ".join(s["text"] for s in segments if s["text"]).strip()
        plain = " ".join(plain.split())
        return plain, segments, style, unknown, pauses

    def map_text(self, text, item=None):
        """Strip the tags out of the text; they become `instructions`.

        An inline `[super happy]` left in `input` would be read out loud --
        Qwen3-TTS has no inline tag vocabulary at all.
        """
        item_id = (item or {}).get("id")
        if item_id != self._plan_item:
            self._plan_item = item_id
            self._plan = []
            self._notes = []

        plain, segments, style, unknown, pauses = self._parse(text)
        instructions = "; ".join(phrase for _, phrase, _ in style) or None
        if instructions and len(instructions) > MAX_INSTRUCTIONS:
            instructions = instructions[:MAX_INSTRUCTIONS]
        self._plan.append({"text": plain, "segments": segments,
                           "instructions": instructions})
        if style or pauses:
            self._notes.append({
                "sentence": text,
                "instructions": instructions,
                "mapped": [{"tag": t, "instruction": p, "source": src}
                           for t, p, src in style],
                "derived": unknown,
                "pauses": [{"tag": t, "silence_ms": ms} for t, ms in pauses],
            })
        return plain

    def tag_map(self, tags):
        """What this engine did with this item's tags.

        Called by the harness BEFORE map_text(), so it is computed from the
        manifest's `tags` column directly and not from map_text() state.
        """
        raw = [t for t in (tags or "").split(",") if t.strip()]
        applied, derived, pause = [], [], []
        for t in raw:
            body = _norm_tag(t)
            if body in PAUSE_TAGS:
                pause.append({"tag": body,
                              "silence_ms": self.pause_ms[PAUSE_TAGS[body]]})
            elif body in TAG_INSTRUCTIONS:
                applied.append({"tag": body,
                                "instruction": TAG_INSTRUCTIONS[body],
                                "source": "table"})
            else:
                derived.append({"tag": body, "instruction": "sound %s" % body,
                                "source": "derived"})
        instruction = "; ".join(a["instruction"] for a in applied + derived) or None
        return {
            "control": "style_prompt",
            "tags": tags,
            "applied": instruction,
            "field": "instructions -> instruct",
            "mapped": applied,
            "derived": derived,
            "pauses": pause,
            "stripped_from_text": True,
            "note": (
                "Qwen3-TTS has no inline tag vocabulary: every tag is stripped "
                "out of `input` (it would be read aloud) and becomes a "
                "natural-language style string on the request's `instructions` "
                "field, which vLLM-Omni maps to the model's `instruct` and "
                "prepends to the talker prompt (serving_speech.py:2547-2550, "
                "prompt_embeds_builder.py:972-979). One fixed string per "
                "(tag, register) pair, from adapters/qwen3_tts.py "
                "TAG_INSTRUCTIONS; `source: derived` marks a tag that was not "
                "in the table and went in verbatim as 'sound <tag>'. Pause "
                "tags are NOT instructions -- they are adapter-side silence "
                "of the stated length, which scoping.md 6 makes free on every "
                "engine."
            ),
        }

    def info(self):
        d = super().info()
        d["load_info"] = self._load_info
        d["tag_table"] = TAG_INSTRUCTIONS
        d["pause_ms"] = self.pause_ms
        return d


def build(**opts):
    return Qwen3TTSAdapter(**opts)
