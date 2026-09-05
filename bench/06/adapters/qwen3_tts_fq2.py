"""faster-qwen3-tts built LOCALLY from the packaging repo — task 06 Part B.

A copy of `bench/05/adapters/qwen3_tts_fq.py` (task 05's fifth engine) with
**instruct enabled**, pointed at a locally built image instead of the
published one. Nothing under `bench/05/` is modified; `TAG_INSTRUCTIONS`,
`PAUSE_TAGS`, `MAX_INSTRUCTIONS`, `_TAG_ANY` and `_norm_tag` are imported
verbatim from `bench/05/adapters/qwen3_tts.py` (the vLLM-Omni Qwen3-TTS
adapter), so the tag -> instruction mapping is literally the same table the
PICK B row used and the two cannot drift apart.

What is different from task 05's row, and it is exactly two documented
settings of the runtime:

1. **The image is built from `mARTin-B78/dgx-spark-faster-qwen3-tts` at the
   current checkout**, so `patches/openai_server.patch`'s v6.9 feature —
   `SpeechRequest.instruct`, *"per-line delivery direction"*, merged after
   (never replacing) the voice's own `instruct` — is in the served binary.
   Task 05 measured the published `:latest-streaming` tag, pushed 2026-06-26,
   which predates v6.9 (2026-07-29) and had no `instruct` field at all; that
   row's `emotion_control` was `none` and every tag was recorded under
   `would_have_been`. Build record, with the packaging commit and the upstream
   commit the unpinned clone landed on:
   `bench/06/engines/qwen3_tts_fq2/BUILD.md`.

   `load()` still *detects* the field from `GET /openapi.json` rather than
   assuming it — same code path, same evidence dict in `summary.json` under
   `load_info.instruct_detection` — so the row states what the served schema
   actually offered. `--adapter-opt instruct=0` / `=1` forces the branch.

2. **`chunk_size: 4`** codec frames in the voice definition
   (`bench/06/engines/qwen3_tts_fq2/config/voices.json`), the value the
   repo's own changelog used at v2 (*"Reduce latency: CUDA warmup,
   chunk_size=4, max-seq-len 2048"*), against the patched server's default of
   12. At the 12.5 Hz codec that is 320 ms of audio decoded before the first
   byte leaves instead of 960 ms. `chunk_size` is a per-voice field, not a
   request field; the adapter reads the effective value out of the same
   `voices.json` the container mounts and records it.

Everything else is task 05's adapter unchanged: cloning is server-side
configuration (`voices.json`), the stream is raw PCM16 with the carry-byte
fix, the seed is per voice (`md5(voice_name) mod 2**31` with no `seed` key),
pauses are adapter-side silence, and one worker thread sends sentences
strictly in order.

Options (`--adapter-opt k=v`), with defaults:

    url=http://127.0.0.1:8013     the container's host port
    voice=ref_voice               the entry in voices.json
    voices_json=<bench/06/engines/qwen3_tts_fq2/config/voices.json>
    model=tts-1                   OpenAI-compat field, ignored by the server
    language=                     omitted by default (per-voice in voices.json)
    instruct=auto                 auto | 1 | 0
    response_format=pcm           pcm | wav
    warmup=1                      one streaming request before the clock
    timeout=300  read_size=65536
    pause_ms=400  short_pause_ms=250  long_pause_ms=700
"""

import json
import os
import queue
import threading

from . import base
from .qwen3_tts import (TAG_INSTRUCTIONS, PAUSE_TAGS, MAX_INSTRUCTIONS,
                        _TAG_ANY, _norm_tag,
                        MODEL_REVISION, DEFAULT_REF_WAV, DEFAULT_REF_TEXT_FILE)

DEFAULT_URL = "http://127.0.0.1:8013"
DEFAULT_VOICE = "ref_voice"

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_VOICES_JSON = os.path.normpath(
    os.path.join(_HERE, "..", "engines", "qwen3_tts_fq2", "config",
                 "voices.json"))

# The locally built image. Tag, config id and the two source commits are in
# bench/06/engines/qwen3_tts_fq2/BUILD.md; the id below is filled in from the
# build that actually ran and is confirmed at load() against /openapi.json.
IMAGE = "faster-qwen3-tts-dgx-spark:local-u026"
IMAGE_ID = "sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb"
PACKAGING_COMMIT = "4eafdc338bc4b5f9115d87edddc79060862bf5ef"   # mARTin-B78, 2026-08-26
UPSTREAM_COMMIT = "5ae964a39fadec39141db779f5c5e4768ddd2b22"    # andimarafioti 0.2.6, read out of the image
BUILD_ARG = "FASTER_QWEN3_TTS_REF=0.2.6"
# The Dockerfile's unpinned `--branch main` clone landed on upstream 0.4.0
# (e2a215f6..., 2026-08-25) and that image BUILT but would not BOOT: the
# Dockerfile's last pip step installs `qwen-asr`, which downgrades
# `transformers` to 4.57.6, and qwen_tts's 0.4.0-era config then calls
# `standardize_rope_params()`, a transformers 5.x API ->
# `AttributeError: 'Qwen3TTSTalkerCodePredictorConfig' object has no attribute
# 'standardize_rope_params'`, container exit 1 after 4 s. Verbatim in
# bench/06/engines/qwen3_tts_fq2/logs/server-boot-fail-upstream0.4.0.log.
# The measured image pins upstream with the Dockerfile's OWN documented build
# arg to 0.2.6 -- the same upstream runtime task 05's published image ran --
# so the packaging patch (v6.9 `instruct`) is the only thing that moved.
# See BUILD.md 3.2.
IMAGE_UNBOOTABLE = {"tag": "faster-qwen3-tts-dgx-spark:local",
                    "id": ("sha256:a3bb090c7d54828a67c8d470123838a4ff73b2704"
                           "8a3acd64372397072d11456"),
                    "upstream": "e2a215f61984c0e72a242f8dd72333338e7672f4"}

# Sampling defaults, from the patched server's own `voice_cfg.get(...)` calls
# and DOCKERHUB_STREAMING.md. Recorded, not sent: they are per-voice config,
# and this task leaves every one of them unset so the defaults apply.
# `repetition_penalty` is NOT a key this server reads at all (grep the patch:
# only temperature / top_k / top_p reach generate_voice_clone_streaming); the
# 1.05 in the brief is the vLLM-Omni deploy YAML's value and is recorded for
# the comparison, not applied here.
SAMPLING_DEFAULTS = {"temperature": 0.8, "top_k": 50, "top_p": 0.9}
SAMPLING_NOT_A_KEY = {"repetition_penalty": 1.05}
CHUNK_SIZE_DEFAULT = 12          # the server's default; this task sets 4


def _voice_seed(voice_name):
    """The server's default seed for a voice with no explicit `seed` key.

    Mirrors `_voice_seed()` in patches/openai_server.patch exactly:
    `int(hashlib.md5(name.encode()).hexdigest(), 16) % (2 ** 31)`.
    """
    import hashlib
    return int(hashlib.md5(voice_name.encode()).hexdigest(), 16) % (2 ** 31)


class Qwen3TTSFaster2Adapter(base.Adapter):
    """One ordered streaming POST per sentence segment, on one worker thread."""

    name = "qwen3_tts_fq2"
    streaming = True
    native_rate = 24000          # server SAMPLE_RATE; confirmed in load()
    emotion_control = "style_prompt"   # settled in load() from /openapi.json
    version = None

    def __init__(self, **opts):
        super().__init__(**opts)
        self.url = str(opts.get("url", DEFAULT_URL)).rstrip("/")
        self.voice = str(opts.get("voice", DEFAULT_VOICE))
        self.model = str(opts.get("model", "tts-1"))
        self.voices_json = os.path.abspath(
            str(opts.get("voices_json", DEFAULT_VOICES_JSON)))
        lang = opts.get("language", "")
        self.language = None if lang in (None, "", "auto", "Auto") else str(lang)
        self.fmt = str(opts.get("response_format", "pcm")).lower()
        self.timeout = float(opts.get("timeout", 300.0))
        self.read_size = int(opts.get("read_size", 1 << 16))
        self.warmup = bool(opts.get("warmup", True))

        ins = opts.get("instruct", "auto")
        if isinstance(ins, bool):
            self._instruct_opt = "1" if ins else "0"
        else:
            self._instruct_opt = str(ins).lower()
        self.instruct_ok = None          # settled in load()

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

        self._plan = []
        self._plan_item = None
        self._fed = 0
        self._load_info = {}

    # -- http ---------------------------------------------------------------
    def _conn(self):
        import http.client
        import urllib.parse
        u = urllib.parse.urlsplit(self.url)
        return (http.client.HTTPConnection(u.hostname, u.port or 80,
                                           timeout=self.timeout),
                u.path)

    def _get_json(self, path):
        conn, bp = self._conn()
        try:
            conn.request("GET", bp + path)
            resp = conn.getresponse()
            body = resp.read()
            if resp.status != 200:
                return None
            return json.loads(body)
        except Exception:
            return None
        finally:
            conn.close()

    def _post_json(self, path, body, stream=False):
        conn, bp = self._conn()
        payload = json.dumps(body).encode()
        conn.request("POST", bp + path, body=payload,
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

    def _speech_body(self, text, stream, instructions=None, fmt=None):
        """The OpenAI-compatible request this server takes.

        No ref_audio / ref_text / task_type: the voice *is* the clone, and it
        lives in voices.json. `instruct` is only added when the served schema
        actually has the field.
        """
        body = {"model": self.model,
                "input": text,
                "voice": self.voice,
                "response_format": (fmt or (self.fmt if stream else "wav"))}
        if self.language:
            body["language"] = self.language
        if instructions and self.instruct_ok:
            body["instruct"] = instructions[:MAX_INSTRUCTIONS]
        return body

    # -- lifecycle ----------------------------------------------------------
    def _detect_instruct(self):
        """Is `instruct` on the served speech-request schema?

        FastAPI publishes the pydantic model at /openapi.json, so this is the
        served code speaking, not the README. Returns (bool, evidence-dict).
        """
        ev = {}
        spec = self._get_json("/openapi.json")
        if not spec:
            ev["openapi"] = "unavailable"
            return None, ev
        schemas = (spec.get("components") or {}).get("schemas") or {}
        names = [n for n in schemas if "speech" in n.lower()
                 or "SpeechRequest" in n]
        ev["schemas"] = sorted(schemas)
        ev["speech_schemas"] = sorted(names)
        for n in names:
            props = sorted((schemas[n].get("properties") or {}))
            ev.setdefault("speech_fields", {})[n] = props
            if "instruct" in props:
                ev["instruct_schema"] = (schemas[n].get("properties") or {}
                                         ).get("instruct")
                return True, ev
        if names:
            return False, ev
        ev["openapi"] = "no speech schema found"
        return None, ev

    def load(self):
        info = {"image": IMAGE, "image_id": IMAGE_ID,
                "packaging_commit": PACKAGING_COMMIT,
                "upstream_commit": UPSTREAM_COMMIT,
                "build_arg": BUILD_ARG,
                "model_revision": MODEL_REVISION,
                "clone_is": "server-side voices.json entry, not a request field",
                "voices_json": self.voices_json,
                "voice": self.voice,
                "sampling_defaults": dict(SAMPLING_DEFAULTS),
                "sampling_not_a_server_key": dict(SAMPLING_NOT_A_KEY),
                "chunk_size_server_default_frames": CHUNK_SIZE_DEFAULT,
                "ref_wav_expected": DEFAULT_REF_WAV,
                "ref_text_file": DEFAULT_REF_TEXT_FILE}

        # -- the voice entry, read from the same file the container mounts
        try:
            with open(self.voices_json, encoding="utf-8") as fh:
                voices = json.load(fh)
        except OSError as e:
            raise RuntimeError("cannot read voices.json at %s: %s"
                               % (self.voices_json, e))
        if self.voice not in voices:
            raise RuntimeError("voice %r not in %s (have: %s)"
                               % (self.voice, self.voices_json,
                                  ", ".join(sorted(voices))))
        cfg = voices[self.voice]
        info["voice_config"] = dict(cfg)
        info["ref_audio_in_container"] = cfg.get("ref_audio")
        info["ref_text"] = cfg.get("ref_text")
        info["chunk_size_frames"] = cfg.get("chunk_size", CHUNK_SIZE_DEFAULT)
        info["chunk_size_ms"] = round(
            1000.0 * float(info["chunk_size_frames"]) / 12.5, 1)
        info["sampling_set_in_voices_json"] = {
            k: cfg[k] for k in ("temperature", "top_k", "top_p") if k in cfg}
        info["seed_explicit"] = cfg.get("seed")
        info["seed_effective"] = (cfg["seed"] if "seed" in cfg
                                  else _voice_seed(self.voice))
        info["seed_source"] = ("voices.json" if "seed" in cfg
                               else "md5(voice_name) mod 2**31 (server default)")

        # the transcript must be the same one every other engine cloned from
        try:
            want = " ".join(open(DEFAULT_REF_TEXT_FILE, encoding="utf-8")
                            .read().split())
            info["ref_text_matches_bench05_ref"] = (
                " ".join(str(cfg.get("ref_text", "")).split()) == want)
        except OSError:
            info["ref_text_matches_bench05_ref"] = None

        # -- what the server says it serves
        health = self._get_json("/health")
        info["health"] = health
        speakers = self._get_json("/speakers")
        info["speakers"] = speakers
        if isinstance(speakers, list) and speakers and self.voice not in speakers:
            raise RuntimeError("server does not serve voice %r; /speakers = %r"
                               % (self.voice, speakers))

        # -- emotion control: detected, forced, or unknown
        detected, ev = self._detect_instruct()
        info["instruct_detection"] = ev
        if self._instruct_opt in ("1", "true", "yes"):
            self.instruct_ok = True
            info["instruct_supported"] = "forced on by --adapter-opt instruct=1"
        elif self._instruct_opt in ("0", "false", "no"):
            self.instruct_ok = False
            info["instruct_supported"] = "forced off by --adapter-opt instruct=0"
        else:
            self.instruct_ok = bool(detected)
            info["instruct_supported"] = (
                "detected from /openapi.json: %s" % detected)
        type(self).emotion_control = "style_prompt" if self.instruct_ok else "none"
        self.emotion_control = type(self).emotion_control
        info["emotion_control"] = self.emotion_control

        # -- native rate, from the engine's own WAV header
        wav = self._post_json("/v1/audio/speech",
                              self._speech_body("Reference check.",
                                                stream=False, fmt="wav"))
        pcm, rate = base.pcm_from_wav_bytes(wav)
        self.native_rate = int(rate)
        info["native_rate"] = self.native_rate
        info["probe_wav_bytes"] = len(wav)
        info["probe_audio_s"] = round(len(pcm) / float(2 * rate), 3)

        # -- warm the CUDA graphs / the cached .pt on the streaming path too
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

        type(self).version = "faster-qwen3-tts local %s / %s @ %s" % (
            UPSTREAM_COMMIT[:12], "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
            MODEL_REVISION[:12])
        self.version = type(self).version
        self._load_info = info
        return info

    # -- the worker ---------------------------------------------------------
    def _ensure_worker(self):
        if self._worker is None or not self._worker.is_alive():
            self._q = queue.Queue()
            self._worker = threading.Thread(target=self._run, daemon=True,
                                            name="qwen3-tts-fq2-synth")
            self._worker.start()

    def open(self, item=None):
        # map_text() runs for every sentence of the item BEFORE open(), so
        # this must not clear self._plan.
        self._item = item or {}
        with self._lock:
            self._out = []
        self._fed = 0
        self._ensure_worker()

    def feed_text(self, text_piece, is_final):
        self._ensure_worker()
        k = self._fed
        self._fed += 1
        plan = self._plan[k] if k < len(self._plan) else None
        if plan is None or plan.get("text") != text_piece:
            plan = {"text": text_piece,
                    "segments": [{"text": text_piece, "silence_ms": 0}],
                    "instructions": None, "resync": True}
        self._q.put((plan, bool(is_final)))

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
                        n = int(self.native_rate * ms / 1000.0)
                        self._emit({"type": "audio", "pcm": b"\x00\x00" * n,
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
            # `response_format="pcm"` is one continuous PCM16 stream and
            # read1() can split a 2-byte sample across two reads; the harness
            # drops a trailing odd byte, which would shift the rest of the
            # utterance by one byte and turn it into full-scale noise. Carry it.
            carry = b""
            first = True
            while True:
                chunk = resp.read1(self.read_size)
                if not chunk:
                    break
                if first and self.fmt == "wav":
                    if chunk[:4] == b"RIFF":
                        chunk = chunk[44:]
                    first = False
                if carry:
                    chunk = carry + chunk
                    carry = b""
                if len(chunk) % 2:
                    carry = chunk[-1:]
                    chunk = chunk[:-1]
                if not chunk:
                    continue
                self._emit({"type": "audio", "pcm": chunk,
                            "sample_rate": self.native_rate,
                            "wall_s": base.now(), "sentence": text})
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
        """(plain, segments, style, unknown, pauses) — same split as
        adapters/qwen3_tts.py, so the two engines are handed the same text."""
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
                unknown.append(body)
                style.append((body, "sound %s" % body, "derived"))
        buf.append(text[pos:])
        tail = " ".join("".join(buf).split())
        if tail or not segments:
            segments.append({"text": tail, "silence_ms": 0})
        plain = " ".join(s["text"] for s in segments if s["text"]).strip()
        return " ".join(plain.split()), segments, style, unknown, pauses

    def map_text(self, text, item=None):
        """Strip every tag out of the text; the tag rides on `instruct`.

        Qwen3-TTS has no inline tag vocabulary at all, so an `[super happy]`
        left in `input` is read out loud. With `instruct` served, the tag
        becomes the same natural-language style string the vLLM-Omni adapter
        puts on `instructions` — TAG_INSTRUCTIONS is imported from it.
        """
        item_id = (item or {}).get("id")
        if item_id != self._plan_item:
            self._plan_item = item_id
            self._plan = []

        plain, segments, style, _unknown, _pauses = self._parse(text)
        instructions = None
        if self.instruct_ok:
            instructions = "; ".join(p for _, p, _ in style) or None
            if instructions and len(instructions) > MAX_INSTRUCTIONS:
                instructions = instructions[:MAX_INSTRUCTIONS]
        self._plan.append({"text": plain, "segments": segments,
                           "instructions": instructions})
        return plain

    def tag_map(self, tags):
        raw = [t for t in (tags or "").split(",") if t.strip()]
        applied, derived, pause = [], [], []
        for t in raw:
            body = _norm_tag(t)
            if body in PAUSE_TAGS:
                pause.append({"tag": body,
                              "silence_ms": self.pause_ms[PAUSE_TAGS[body]]})
            elif body in TAG_INSTRUCTIONS:
                applied.append({"tag": body, "instruction": TAG_INSTRUCTIONS[body],
                                "source": "table"})
            else:
                derived.append({"tag": body, "instruction": "sound %s" % body,
                                "source": "derived"})
        instruction = "; ".join(a["instruction"]
                                for a in applied + derived) or None

        if self.instruct_ok:
            return {
                "control": "style_prompt",
                "tags": tags,
                "applied": instruction,
                "field": "instruct (per-request, merged after the voice's own)",
                "mapped": applied, "derived": derived, "pauses": pause,
                "stripped_from_text": True,
                "note": (
                    "This image was built from the packaging repo's current "
                    "checkout, so it carries the v6.9 (2026-07-29) per-request "
                    "`instruct` field that the published :latest-streaming tag "
                    "used by task 05 did not have. The server appends it to the "
                    "voice's own `instruct` from voices.json rather than "
                    "replacing it (_merge_instruct in patches/"
                    "openai_server.patch); this task's voice has none, so the "
                    "request string is the whole instruction. Every tag is "
                    "stripped out of `input` -- Qwen3-TTS has no inline tag "
                    "vocabulary and would read it aloud -- and becomes the same "
                    "fixed natural-language string adapters/qwen3_tts.py uses "
                    "(TAG_INSTRUCTIONS is imported from bench/05, not "
                    "re-typed). Pause tags are adapter-side silence, per "
                    "scoping.md 6."),
            }
        return {
            "control": "none",
            "tags": tags,
            "applied": "none -- stripped",
            "field": None,
            "would_have_been": instruction,
            "mapped": [], "derived": [], "pauses": pause,
            "stripped_from_text": True,
            "note": (
                "The served schema has no `instruct` field (checked at load() "
                "against GET /openapi.json, recorded in summary.json "
                "load_info.instruct_detection). For a locally built image that "
                "is a build failure, not an expected state: report it."),
        }

    def info(self):
        d = super().info()
        d["load_info"] = self._load_info
        d["tag_table"] = TAG_INSTRUCTIONS
        d["pause_ms"] = self.pause_ms
        d["image"] = IMAGE
        d["image_id"] = IMAGE_ID
        d["packaging_commit"] = PACKAGING_COMMIT
        d["upstream_commit"] = UPSTREAM_COMMIT
        d["build_arg"] = BUILD_ARG
        d["image_built_but_unbootable"] = dict(IMAGE_UNBOOTABLE)
        return d


def build(**opts):
    return Qwen3TTSFaster2Adapter(**opts)
