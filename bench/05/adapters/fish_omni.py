"""Task 05 Part C candidate 2: Fish Audio s2-pro on vLLM-Omni.

The server is `bench/05/engines/fish_omni/serve.sh`, which must already be
running (default http://127.0.0.1:8010). Build notes, versions, memory and
every failure: `bench/05/engines/fish_omni/BUILD.md`.

What this adapter talks to
--------------------------
vLLM-Omni's OpenAI-compatible `POST /v1/audio/speech`
(`vllm_omni/entrypoints/openai/api_server.py:1335`). Two request shapes
matter here:

  stream_format="audio", response_format="pcm", stream=true
      raw PCM16 mono little-endian, no header, chunked as the DAC decoder
      produces it -- `serving_speech.py:3567` returns a StreamingResponse of
      `_generate_audio_chunks()`, "each Code2Wav chunk as raw bytes as soon
      as it is decoded". This is the measured path.

  stream=false, response_format="wav"
      one RIFF WAV. Used once in `load()` to read the engine's native sample
      rate out of the header rather than assuming it.

`stream=true` ALONE is not this path: in vllm-omni 0.28.0 it selects SSE
`speech.audio.*` events (protocol/audio.py:88-100). RRRobot's cortex adapter
(`cortex/engines/streaming_tts.py:200`) sends bare `stream: true` because it
runs against vLLM-Omni 0.22, where that still meant raw PCM. Here it does
not, and `stream_format` has to be explicit.

Voice cloning
-------------
s2-pro has NO built-in speaker: every request needs a reference
(`engines/fish-s2/README.md:58`). Two ways, both supported by the server:

  * upload once to `POST /v1/audio/voices` (multipart: `audio_sample`,
    `name`, `ref_text`, `consent`) and then pass `voice: <name>`;
  * inline `ref_audio` + `ref_text` on every request -- and the Fish adapter
    REJECTS `ref_audio` without `ref_text`
    (`tts_adapters/fish_speech.py:37`).

This adapter uploads once in `load()`, out of the measured window, so the
per-item request carries only the voice name.

The reference is **Ryan's cloned voice**: `bench/05/ref/voice.wav` (24 kHz mono
PCM16, 9.68 s, sha256 3833d22d...) with `bench/05/ref/voice.txt` as `ref_text`
-- the same pair RRRobot uploads as the speaker "sohee"
(`cortex/engines/fish-s2/run-fish-s2.sh:41-42,100-107`), copied into this repo
with `bench/05/ref/PROVENANCE.md`. The speaker name and the consent string are
RRRobot's too (`run-fish-s2.sh:104,106`), so a request built here is the same
request the production stack sends. `ref_text` is not optional decoration: it
is what puts the clone in in-context-learning mode rather than x-vector-only,
and the server stores it with the voice.

The LibriSpeech stand-in used before Ryan's clip arrived is still selectable:

    --adapter-opt ref_wav=bench/05/ref/ref-librispeech-5105.wav \
    --adapter-opt ref_text_file=bench/05/ref/ref-librispeech-5105.txt \
    --adapter-opt voice=hexapod-librispeech

Emotion control
---------------
`emotion_control = "tags"`. Fish takes free-form inline `[tags]` in the input
text -- `[whispers]`, `[super happy]`, `[laughing]` -- NOT the `instructions`
field, which s2-pro ignores (`cortex/DESIGN.md:151`,
`cortex/engines/fish-s2/README.md:61`). RRRobot's production tag table is
`cortex/engines/streaming_tts.py:152-165`.

So `map_text()` is the identity *in Fish's tag syntax*: whatever bracket
style the manifest uses for an inline tag, it is rewritten to `[...]` and
left in the text. Nothing is stripped and nothing is moved to a parameter.
`<...>` forms (an SSML-ish `<break/>`) have no Fish equivalent and are
dropped, which `tag_map()` records per item.
"""

import json
import os
import queue
import re
import threading
import uuid

from . import base

DEFAULT_URL = "http://127.0.0.1:8010"
DEFAULT_MODEL = "fishaudio/s2-pro"

# RRRobot's own speaker name and consent string for this clip, so the request
# this adapter builds is the one the production stack builds:
#   cortex/engines/fish-s2/run-fish-s2.sh:104  -F "name=sohee"
#   cortex/engines/fish-s2/run-fish-s2.sh:106  -F "consent=Owner-provided reference for local TTS."
DEFAULT_VOICE = "sohee"
DEFAULT_CONSENT = "Owner-provided reference for local TTS."

_HERE = os.path.dirname(os.path.abspath(__file__))
_REF = os.path.join(_HERE, "..", "ref")
# Ryan's cloned-voice reference, arrived 2026-09-05; bench/05/ref/PROVENANCE.md.
DEFAULT_REF_WAV = os.path.join(_REF, "voice.wav")
DEFAULT_REF_TEXT_FILE = os.path.join(_REF, "voice.txt")

# One inline tag in any of the manifest's bracket styles. Kept in step with
# base._TAG_RE; the difference is that this one CAPTURES the body so it can be
# re-emitted in Fish's syntax instead of thrown away.
_TAG_ANY = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]|\{([^{}]*)\}|<([^<>]*)>")


def _to_fish_tags(text):
    """Rewrite every inline tag to Fish's `[tag]`. Returns (text, mapping).

    `mapping` is the per-sentence record of what happened to each tag, which
    `tag_map()` aggregates for the JSONL.
    """
    applied = []
    dropped = []

    def sub(m):
        paren, square, brace, angle = m.group(1), m.group(2), m.group(3), m.group(4)
        if angle is not None:                 # <break time="0.3s"/> and friends
            dropped.append(m.group(0))        # no Fish equivalent
            return " "
        body = paren if paren is not None else (square if square is not None else brace)
        body = (body or "").strip()
        if not body:
            dropped.append(m.group(0))
            return " "
        applied.append((m.group(0), "[%s]" % body))
        return " [%s] " % body

    out = " ".join(_TAG_ANY.sub(sub, text or "").split())
    return out, applied, dropped


class FishOmniAdapter(base.Adapter):
    """One HTTP streaming request per sentence, on a worker thread."""

    name = "fish_omni"
    streaming = True
    native_rate = 44100          # confirmed from the WAV header in load()
    emotion_control = "tags"
    version = None               # filled in by load() from /v1/models + BUILD.md

    def __init__(self, **opts):
        super().__init__(**opts)
        self.url = str(opts.get("url", DEFAULT_URL)).rstrip("/")
        self.model = str(opts.get("model", DEFAULT_MODEL))
        self.voice = str(opts.get("voice", DEFAULT_VOICE))
        self.ref_wav = os.path.abspath(str(opts.get("ref_wav", DEFAULT_REF_WAV)))
        self.consent = str(opts.get("consent", DEFAULT_CONSENT))
        # ref_text comes from a file beside the clip unless one is given
        # inline; keeping it in the repo is what makes the clone reproducible.
        if "ref_text" in opts:
            self.ref_text = str(opts["ref_text"])
        else:
            rtf = os.path.abspath(str(opts.get("ref_text_file",
                                               DEFAULT_REF_TEXT_FILE)))
            with open(rtf, encoding="utf-8") as f:
                self.ref_text = f.read().strip()
            self.ref_text_file = rtf
        self.timeout = float(opts.get("timeout", 300.0))
        # 0 = hand back whatever the socket returns, which is the engine's own
        # chunk granularity. Anything else would invent one.
        self.read_size = int(opts.get("read_size", 1 << 16))
        self.warmup = bool(opts.get("warmup", True))

        self._out = []
        self._lock = threading.Lock()
        self._q = None
        self._worker = None
        self._item = None
        self._pending = 0
        self._tagnotes = []

    # -- http --------------------------------------------------------------
    def _conn(self):
        import http.client
        import urllib.parse
        u = urllib.parse.urlsplit(self.url)
        return http.client.HTTPConnection(u.hostname, u.port or 80,
                                          timeout=self.timeout), u.path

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
        field("consent", self.consent)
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

    def _speech_body(self, text, stream):
        body = {
            "model": self.model,
            "input": text,
            "voice": self.voice,
        }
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

        All three are outside the measured window on purpose. The warm-up
        matters: RRRobot records a one-time ~29 s Triton JIT on the first
        request (`cortex/engines/fish-s2/run-fish-s2.sh:132`), and a pass
        whose first item carries it is not measuring the engine.
        """
        info = {}
        # 1. the model the server is actually serving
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

        # 2. the cloning reference
        info["voice"] = self._upload_voice()

        # 3. the native sample rate, from the engine's own WAV header
        wav = self._post_json("/v1/audio/speech",
                              self._speech_body("Reference check.", stream=False))
        pcm, rate = base.pcm_from_wav_bytes(wav)
        self.native_rate = int(rate)
        info["native_rate"] = self.native_rate
        info["probe_wav_bytes"] = len(wav)

        # 4. warm the JIT on the streaming path too
        if self.warmup:
            conn, resp = self._post_json(
                "/v1/audio/speech",
                self._speech_body("Warming up.", stream=True), stream=True)
            n = 0
            while True:
                b = resp.read1(self.read_size)
                if not b:
                    break
                n += len(b)
            conn.close()
            info["warmup_pcm_bytes"] = n

        type(self).version = "vllm-omni 0.28.0 / %s" % self.model
        self.version = type(self).version
        self._info_extra = info
        return info

    def _ensure_worker(self):
        """One worker, one queue, strictly in order.

        The first version of this adapter started a thread per sentence. With
        RTF > 1 on this box sentence k is still streaming when sentence k+1 is
        sent, so their chunks interleave in `_out` and the assembled listening
        WAV has the two sentences woven together -- measured on item 06, whose
        chunk order came out
        (s0 x12, s1 x8, s0 x3, s1 x4, s0 x3, s1 x3, ...) and whose round-trip
        transcript had 14 insertions. Audio cannot be played out of order, so
        this is also what a gateway has to do; `qwen3_tts.py` is built the same
        way for the same reason.
        """
        if self._worker is None or not self._worker.is_alive():
            self._q = queue.Queue()
            self._worker = threading.Thread(target=self._run, daemon=True,
                                            name="fish-omni-synth")
            self._worker.start()

    def _run(self):
        while True:
            job = self._q.get()
            if job is None:
                return
            text, is_final = job
            self._synth(text, is_final)

    def open(self, item=None):
        self._item = item or {}
        with self._lock:
            self._out = []
        self._pending = 0
        self._tagnotes = []
        self._ensure_worker()
        while True:                      # drop anything an errored item left
            try:
                self._q.get_nowait()
            except queue.Empty:
                break

    def feed_text(self, text_piece, is_final):
        """Queue one sentence and return at once."""
        text = (text_piece or "").strip()
        with self._lock:
            self._pending += 1
        self._ensure_worker()
        self._q.put((text, bool(is_final)))

    def _synth(self, text, is_final):
        try:
            if text:
                conn, resp = self._post_json(
                    "/v1/audio/speech",
                    self._speech_body(text, stream=True), stream=True)
                try:
                    # A socket read is not a sample boundary. `response_format
                    # = "pcm"` is one continuous PCM16 stream and read1() will
                    # happily split a 2-byte sample across two reads (measured
                    # on this server: sizes ... 8186, 8198, 8185, 65536, 28679
                    # ...). The harness treats every chunk as whole samples and
                    # DROPS a trailing odd byte (tts_feed.py:497), which shifts
                    # the whole rest of the utterance by one byte and turns it
                    # into full-scale noise. So carry the odd byte over here.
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
        except Exception as e:
            with self._lock:
                self._out.append({"type": "error", "wall_s": base.now(),
                                  "error": "%s: %s" % (type(e).__name__, e)})
        finally:
            with self._lock:
                self._pending -= 1
                if is_final:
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
        out, applied, dropped = _to_fish_tags(text)
        if applied or dropped:
            self._tagnotes.append({"sentence": text, "applied": applied,
                                   "dropped": dropped})
        return out

    def tag_map(self, tags):
        applied = [b for n in self._tagnotes for _, b in n["applied"]]
        dropped = [d for n in self._tagnotes for d in n["dropped"]]
        return {
            "control": "tags",
            "tags": tags,
            "applied": applied,
            "dropped": dropped,
            "syntax": "[tag]",
            "note": ("Fish s2-pro takes free-form inline [tags] in the input "
                     "text; the manifest's tag bodies are passed through "
                     "verbatim, only the brackets are rewritten. The "
                     "`instructions` field is NOT used -- s2-pro ignores it. "
                     "<...> forms have no Fish equivalent and are dropped."),
        }

