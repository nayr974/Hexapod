"""faster-qwen3-tts (mARTin-B78 DGX-Spark GB10 image) — task 05 fifth engine.

The **same weights** as `adapters/qwen3_tts.py` (`Qwen/Qwen3-TTS-12Hz-1.7B-Base`
@ `fd4b2543…`, the snapshot already in this box's HF cache) behind a **different
runtime**: `andimarafioti/faster-qwen3-tts` in the prebuilt arm64 container
`martinb78/faster-qwen3-tts-dgx-spark:latest-streaming`, instead of vLLM-Omni
0.28.0 in `/home/ryan/venvs/qwen3-tts`. So the row this adapter produces is a
runtime comparison at fixed weights. Scoping: `bench/05/scoping.md`
§"Fifth engine: faster-qwen3-tts (GB10 image)". Build and the digest actually
run: `bench/05/engines/qwen3_tts_fq/BUILD.md`.

Four things differ from `qwen3_tts.py` and all four are visible here.

1. **Cloning is server-side configuration, not a request field.** There is no
   `ref_audio` / `ref_text` / `task_type` on this API. A voice is a named entry
   in `voices.json` (`ref_audio`, `ref_text`, `language`, optional `seed`,
   `chunk_size`, `temperature`, `top_k`, `top_p`) and the request names it with
   `voice`. `bench/05/engines/qwen3_tts_fq/config/voices.json` defines exactly
   one voice, `ref_voice`, pointing at `bench/05/ref/voice.wav` (bind-mounted
   read-only at `/voices/voice.wav`) with `bench/05/ref/voice.txt` as its
   transcript — byte-identical text to the `ref_text` `qwen3_tts.py` sends. The
   adapter reads that file at `load()` and copies it into the record, so a run
   states the clone it actually used.

2. **The stream is raw PCM16, and `response_format: "pcm"` is what we ask for.**
   The server's `create_speech` returns a `StreamingResponse` that yields codec
   chunks as they decode: for `wav` a header with an unknown length followed by
   PCM, for `pcm` the PCM alone. Same octet-stream shape as the vLLM-Omni path
   and the same hazard — a socket read is not a sample boundary — so the same
   carry-byte fix is here (see `_stream_one`).

3. **Emotion control may not exist in the published image, and the adapter
   detects it rather than assuming it.** Per-request `instruct` on the *clone*
   server is the repo's **v6.9** feature (2026-07-29), and the newest published
   image tag was pushed **2026-06-26** (scoping F.3). FastAPI publishes the
   request model, so `load()` reads `GET /openapi.json` and looks for
   `instruct` on the speech-request schema:

     - present  -> `emotion_control = "style_prompt"`, each tag becomes the same
       natural-language string `adapters/qwen3_tts.py` uses (`TAG_INSTRUCTIONS`
       is imported from it verbatim, not re-typed, so the two engines cannot
       drift apart) and rides on `instruct`.
     - absent   -> `emotion_control = "none"`. Tags are still stripped out of
       `input` — Qwen3-TTS has no inline tag vocabulary, so `[super happy]`
       left in the text is read out loud — and `tag_map()` records that nothing
       was substituted. That is a measurement, not a failure
       (`README-adapters.md`, "the tag-mapping duty").

   `--adapter-opt instruct=0` or `=1` forces the branch; the default is `auto`.

4. **The seed is per *voice*, not per request.** There is no `seed` field on
   this API. `_seed_rng(voice_cfg.get("seed", _voice_seed(voice_name)))` runs
   once per request just before generation, where `_voice_seed` is
   `md5(voice_name) mod 2**31` — so an entry with no `seed` key is still
   deterministic, and changing the seed means changing `voices.json` (by hand,
   or through this server's own `POST /voice-seed`). The adapter reads the
   effective seed out of the local `voices.json` at `load()` and records it; it
   never writes it. The drift renders in `bench/05/runs/drift/qwen3_tts_fq/`
   are what exercise it.

Pause tags are adapter-side silence, exactly as in `qwen3_tts.py` and for the
same reason (`scoping.md` §6: a pause is free on every engine and must not
count for or against any of them). Defaults `pause_ms=400`,
`short_pause_ms=250`, `long_pause_ms=700`.

Ordering: one worker thread, one queue, strictly in order — sentence k+1 is not
sent until sentence k has finished streaming. The server holds a global
`_model_lock` for the whole of each generation anyway, so it could not
interleave even if we asked it to.

Options (`--adapter-opt k=v`), with defaults:

    url=http://127.0.0.1:8013     the container's host port
    voice=ref_voice               the entry in voices.json
    voices_json=<engines/qwen3_tts_fq/config/voices.json>
    model=tts-1                   OpenAI-compat field, ignored by the server
    language=                     omitted by default: not a field on this
                                  server's request model; it is per-voice in
                                  voices.json (set to "English" there)
    instruct=auto                 auto | 1 | 0  (see 3 above)
    response_format=pcm           pcm | wav
    warmup=1                      one streaming request before the clock
    timeout=300  read_size=65536
    pause_ms=400  short_pause_ms=250  long_pause_ms=700

Nothing here imports torch, numpy or any engine client: it is `http.client`
and the stdlib, so it runs under the system python3 like every other adapter.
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
    os.path.join(_HERE, "..", "engines", "qwen3_tts_fq", "config", "voices.json"))

# The image this adapter was written against. Confirmed at load() from
# /openapi.json and, out of band, by reading /app out of the container; the
# digest that actually ran is in engines/qwen3_tts_fq/BUILD.md.
IMAGE = "martinb78/faster-qwen3-tts-dgx-spark:latest-streaming"
IMAGE_DIGEST = ("sha256:0438723a00ff1968c045446ac371b8de8285291c0f2baed659c56b"
                "2b3a1316ed")

# Sampling defaults, from the patched server's own `voice_cfg.get(...)` calls
# and DOCKERHUB_STREAMING.md. Recorded, not sent: they are per-voice config.
SAMPLING_DEFAULTS = {"temperature": 0.8, "top_k": 50, "top_p": 0.9}
CHUNK_SIZE_DEFAULT = 12          # codec frames; 12.5 Hz codec -> 960 ms


def _voice_seed(voice_name):
    """The server's default seed for a voice with no explicit `seed` key.

    Mirrors `_voice_seed()` in patches/openai_server.patch exactly:
    `int(hashlib.md5(name.encode()).hexdigest(), 16) % (2 ** 31)`.
    """
    import hashlib
    return int(hashlib.md5(voice_name.encode()).hexdigest(), 16) % (2 ** 31)


class Qwen3TTSFasterAdapter(base.Adapter):
    """One ordered streaming POST per sentence segment, on one worker thread."""

    name = "qwen3_tts_fq"
    streaming = True
    native_rate = 24000          # server SAMPLE_RATE; confirmed in load()
    emotion_control = "none"     # upgraded to style_prompt in load() if the
                                 # served schema has `instruct`
    version = None

    def __init__(self, **opts):
        super().__init__(**opts)
        self.url = str(opts.get("url", DEFAULT_URL)).rstrip("/")
        self.voice = str(opts.get("voice", DEFAULT_VOICE))
        self.model = str(opts.get("model", "tts-1"))
        self.voices_json = os.path.abspath(
            str(opts.get("voices_json", DEFAULT_VOICES_JSON)))
        # `language` is NOT on this server's SpeechRequest (verified: the baked
        # /app/examples/openai_server.py has only model/input/voice/
        # response_format/speed). It is a per-voice field in voices.json, which
        # this task sets to "English". Sending it per request would be silently
        # dropped by pydantic, so the default is to omit it; --adapter-opt
        # language=X forces it on anyway, for a future image that has the field.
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
        lives in voices.json (see the module docstring). `instruct` is only
        added when the served schema actually has the field.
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
                return True, ev
        if names:
            return False, ev
        ev["openapi"] = "no speech schema found"
        return None, ev

    def load(self):
        info = {"image": IMAGE, "image_digest": IMAGE_DIGEST,
                "model_revision": MODEL_REVISION,
                "clone_is": "server-side voices.json entry, not a request field",
                "voices_json": self.voices_json,
                "voice": self.voice,
                "sampling_defaults": dict(SAMPLING_DEFAULTS),
                "chunk_size_default_frames": CHUNK_SIZE_DEFAULT,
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

        type(self).version = "faster-qwen3-tts %s / %s @ %s" % (
            IMAGE_DIGEST[7:19], "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
            MODEL_REVISION[:12])
        self.version = type(self).version
        self._load_info = info
        return info

    # -- the worker ---------------------------------------------------------
    def _ensure_worker(self):
        if self._worker is None or not self._worker.is_alive():
            self._q = queue.Queue()
            self._worker = threading.Thread(target=self._run, daemon=True,
                                            name="qwen3-tts-fq-synth")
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
                    # the server writes a 44-byte RIFF header with an unknown
                    # length before the first samples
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
        """Strip every tag out of the text.

        Unconditional, and for a reason that does not depend on whether
        `instruct` exists: Qwen3-TTS has no inline tag vocabulary at all, so an
        `[super happy]` left in `input` is read out loud. When `instruct` is
        served the tag becomes a style string on the same request; when it is
        not, the tag is simply gone and `tag_map()` says so.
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
                    "faster-qwen3-tts serves a per-request `instruct` field "
                    "(the repo's v6.9 feature). The server appends it to the "
                    "voice's own `instruct` from voices.json rather than "
                    "replacing it (_merge_instruct in patches/"
                    "openai_server.patch); this task's voice has none, so the "
                    "request string is the whole instruction. Every tag is "
                    "stripped out of `input` -- Qwen3-TTS has no inline tag "
                    "vocabulary and would read it aloud -- and becomes the same "
                    "fixed natural-language string adapters/qwen3_tts.py uses "
                    "(TAG_INSTRUCTIONS is imported from it, not re-typed). "
                    "Pause tags are adapter-side silence, per scoping.md 6."),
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
                "The image served here has no `instruct` field on its speech "
                "request (checked at load() against GET /openapi.json, "
                "recorded in summary.json load_info.instruct_detection): "
                "per-request `instruct` for the clone server is the repo's "
                "v6.9 feature, 2026-07-29, and the newest published image tag "
                "was pushed 2026-06-26 (scoping.md F.3). So this engine has NO "
                "emotion control on this endpoint. Tags are still stripped out "
                "of `input`, because Qwen3-TTS has no inline tag vocabulary and "
                "would read `[super happy]` aloud; nothing is substituted. "
                "`would_have_been` is the string the same tags map to on "
                "adapters/qwen3_tts.py, recorded so the two rows can be read "
                "together. Pause tags are adapter-side silence, per "
                "scoping.md 6, and are unaffected."),
        }

    def info(self):
        d = super().info()
        d["load_info"] = self._load_info
        d["tag_table"] = TAG_INSTRUCTIONS
        d["pause_ms"] = self.pause_ms
        d["image"] = IMAGE
        d["image_digest"] = IMAGE_DIGEST
        return d


def build(**opts):
    return Qwen3TTSFasterAdapter(**opts)
