#!/usr/bin/env python3
"""Task 68: is the engine's host-RSS growth caused by IMAGES, or by any uncached prefill?

WHAT THIS ANSWERS
-----------------
`VLLM::EngineCore` grows RssAnon monotonically in quantised steps (24,484 kB x7,
30,604 kB x1), and every step so far has landed on the perception "describe"
request: ~2,296 prompt tokens, no prefix reuse, one camera frame attached. A
17,453-token text-only request with 16,000 tokens prefix-cached costs ~84 kB over
120 s -- nothing. Two stories fit that evidence:

  (A) the IMAGE path leaks -- something per distinct image (a content-hashed
      multimodal cache, a pinned encoder buffer, a per-frame arena) is retained;
  (B) nothing about images matters -- ANY request with ~2.3k UNCACHED prompt
      tokens grows the process, and the describe is simply the only such request
      the robot sends.

Three arms, all matched to ~2,300 uncached prompt tokens, separate them:

  IMG-DISTINCT   N requests, a DIFFERENT synthetic frame each time.
  IMG-SAME       N requests, byte-for-byte the SAME frame every time.
  TEXT           N requests, text only, no image at all.  (the control)

Read it like this:

  step every time in all three arms      -> story (B). Not an image bug. Any
                                            sufficiently uncached prefill does it.
  step every time in both IMG arms,
    nothing in TEXT                      -> story (A), and it is NOT keyed on
                                            image content: it is per image-bearing
                                            request.
  step every time in IMG-DISTINCT,
    once (or never) in IMG-SAME,
    nothing in TEXT                      -> story (A) keyed on image CONTENT: a
                                            content-hashed cache that never evicts.
                                            This is the headline outcome.
  nothing anywhere                       -> the synthetic frame is not the same
                                            shape as the real one. Check the
                                            prompt_tokens column first (below).

WHY EVERY ARM CARRIES A UNIQUE NONCE (the judgement call that matters)
----------------------------------------------------------------------
The naive IMG-SAME -- identical image AND identical text -- is worthless. The
whole prompt would be identical, vLLM's prefix cache would hit on requests 2..N,
prefill would be SKIPPED, and the arm would show zero growth for a reason that
has nothing to do with image hashing. It would "confirm" story (A) no matter
which story is true.

So every request in every arm begins its user text with a fresh random nonce,
placed BEFORE the image part. The prefix cache diverges at the nonce, the image
is genuinely re-prefilled every single time, and IMG-DISTINCT vs IMG-SAME then
differ in EXACTLY ONE THING: whether the image bytes repeat. `cached_tokens` is
recorded per request so you can see for yourself that no arm is riding the cache
(expect ~0, or at most the ~60-token shared system prompt).

WHAT WAS MATCHED TO THE REAL DESCRIBE (read from the repo, not guessed)
-----------------------------------------------------------------------
  perception/src/perception/gist.py:445-457  `describe_messages()` -- "camera.describe_messages,
      verbatim in shape": system=DESCRIBE_SYSTEM, then a user turn whose content
      is [ {"type":"text"}, {"type":"image_url","image_url":{"url": ...}} ].
      NO `detail` parameter is sent -- neither here nor in brain's copy.
  perception/src/perception/gist.py:447      data URL is exactly
      "data:image/jpeg;base64," + b64(jpeg)     (brain/src/brain/tools/camera.py:271-273 agrees)
  perception/src/perception/gist.py:146-147  MAX_PX = 640, JPEG_QUALITY = 85
  perception/src/perception/gist.py:406-425  `downscale_jpeg()` fits the LONGEST
      edge to 640 and re-encodes at quality 85.
  perception/src/perception/ingest_head.py:7 the source frame off the Pi is
      1920x1080 JPEG.  1920x1080 fitted to a 640 longest edge  ->  640x360.
  perception/src/perception/gist.py:219-225  DESCRIBE_SYSTEM and QUESTION, copied
      verbatim below so the token profile of the scaffolding matches.
  perception/src/perception/gist.py:/TierBClient.complete/  the request body is
      {model, messages, priority: 1, chat_template_kwargs:{enable_thinking: false},
      max_tokens} and nothing else. This script sends the same body, with
      max_tokens dropped to 8 -- we are measuring prefill/admission, not decode.

  ENCODER DIFFERENCE, stated plainly: the robot re-encodes with cv2 when cv2 is
  present (gist.py:406) and falls back to Pillow (gist.py:428). This box's venv
  has Pillow 12.3.0 and numpy 2.5.2 but NO cv2, so this script takes the Pillow
  path -- same 640 px fit, same quality 85, same `optimize=True`. The JPEG BYTES
  therefore differ slightly from cv2's; the decoded PIXEL geometry, and hence the
  token count the engine sees, does not.

  NOT matched, and you should check it: the real describe measures ~2,296 prompt
  tokens. A 640x360 frame plus this scaffolding is unlikely to reach that on its
  own, so the real call's prompt must carry more text than `describe_messages`
  alone -- or the processor resizes UP. This script therefore pads every arm's
  text so all three land near --match-tokens (default 2300) as measured by the
  engine's own /tokenize, and prints the ACTUAL usage.prompt_tokens per request.
  If the IMG arms' prompt_tokens come out far from 2,296, the arms are still
  mutually comparable (that is what decides the question) but they are no longer
  a replica of the live describe -- say so in the writeup.

SAFETY (this box has an 11 GiB floor rule)
------------------------------------------
  * sequential requests only, never concurrent;
  * pre-flight REFUSES to start if /proc/meminfo MemAvailable < --min-mem-avail-gib
    (default 11.5 GiB), and re-checks before every single request;
  * ABORTS the moment RssAnon has grown more than --max-total-mib (default 400)
    since the start;
  * read-only on the engine host side: /proc/<pid>/status and nothing else. No
    sudo, no docker exec, no process-name search, no restart, no reconfiguration.
  * if the engine does not answer, it RAISES. It never quietly records zeros.

CREDENTIALS
-----------
It never opens ~/.config/hexapod/*.env and never prints a key. If the engine
needs auth, pass --key-env NAME and export that one variable yourself, e.g.

    export HEXAPOD_ENGINE_KEY="$(grep -m1 '^PERCEPTION_GIST_KEY=' \
        ~/.config/hexapod/perception.env | cut -d= -f2-)"
    ... --key-env HEXAPOD_ENGINE_KEY

The pre-flight GET /v1/models tells you whether you need it at all: a 401/403
there is the only reason to bother.

USAGE
-----
    /home/ryan/Repos/Hexapod/.venv/bin/python bench/68/gx10-1/mm_probe.py --dry-run
    /home/ryan/Repos/Hexapod/.venv/bin/python bench/68/gx10-1/mm_probe.py \
        --iters 8 --pid 4159982 --base-url http://127.0.0.1:8000

Raw rows land under /home/ryan/bench-archive/68/ (NOT under bench/ -- nothing over
5 MB goes in the repo).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import math
import os
import random
import sys
import time
import urllib.parse
from datetime import datetime, timezone

# ---------------------------------------------------------------- constants
# Verbatim from perception/src/perception/gist.py:219-225 (== brain/src/brain/tools/camera.py:97-105).
DESCRIBE_SYSTEM = (
    "You are the robot's eyes. Describe what is in the frame in two or three "
    "plain sentences: the people and what they are doing, the objects, the "
    "setting and the light. Report only what is visible. No preamble, no "
    "speculation, no commentary about the image or the camera."
)
QUESTION = "What is in front of you right now?"

MAX_PX = 640              # gist.py:146
JPEG_QUALITY = 85         # gist.py:147
PRIORITY = 1              # gist.py:152, sent on the real describe
FRAME_W, FRAME_H = 640, 360   # 1920x1080 (ingest_head.py:7) fitted to a 640 longest edge

ARMS = ("IMG-DISTINCT", "IMG-SAME", "TEXT")
KIB = 1024

# A small pronounceable vocabulary. Padding has to be UNIQUE per request (so it
# cannot be prefix-cached) but still tokenizer-ordinary, so the padded arms are
# ~1 token per word rather than a pile of byte-fallback fragments.
SYLL_A = ("ba", "de", "fi", "go", "hu", "ka", "le", "mi", "no", "pu",
          "ra", "se", "ti", "vo", "wu", "za", "cle", "dra", "fla", "gro")
SYLL_B = ("ndel", "rtan", "sil", "mor", "vek", "tish", "lun", "pardo", "nest",
          "riko", "fant", "gulo", "mera", "tond", "shen", "vali", "prex", "quil")


class EngineDown(RuntimeError):
    """The engine did not answer. Loud on purpose -- never a silent zero."""


class SafetyStop(RuntimeError):
    """A hard floor or ceiling was hit. The probe stops where it stands."""


# ---------------------------------------------------------------- /proc reads
def read_status_kb(pid: int, field: str = "RssAnon") -> int:
    """One field of /proc/<pid>/status, in kB. Read-only, no ptrace needed."""
    path = f"/proc/{pid}/status"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith(field + ":"):
                    return int(line.split()[1])
    except FileNotFoundError:
        raise SafetyStop(f"{path} is gone -- pid {pid} is no longer alive. "
                         "Stopping rather than reporting zeros.") from None
    except PermissionError:
        raise SafetyStop(f"cannot read {path} (permission). No sudo here.") from None
    raise SafetyStop(f"{path} has no {field} line")


def read_mem_available_kb() -> int:
    with open("/proc/meminfo", "r", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])
    raise SafetyStop("/proc/meminfo has no MemAvailable line")


def describe_pid(pid: int) -> dict:
    """comm + cmdline, so we can prove we are watching the EngineCore and not a neighbour."""
    out = {"pid": pid, "comm": "", "cmdline": ""}
    try:
        with open(f"/proc/{pid}/comm", "r", encoding="utf-8", errors="replace") as handle:
            out["comm"] = handle.read().strip()
    except OSError:
        pass
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            out["cmdline"] = handle.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
    except OSError:
        pass
    return out


# ---------------------------------------------------------------- synthetic frames
def make_jpeg(width: int, height: int, seed: int, quality: int = JPEG_QUALITY) -> bytes:
    """A deterministic synthetic 'camera frame'.

    Not noise: noise at q85 encodes to a file several times the size of a real
    frame and is nothing like what the camera produces. This builds a smooth
    lit gradient, a few seeded blocks and soft banding, plus a per-seed patch
    that guarantees the content hash differs. The result encodes to roughly the
    size band a real 640x360 q85 frame does, which the row's `image_bytes`
    column lets you check against perception's own logged frame sizes.
    """
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:                                  # pragma: no cover
        raise SystemExit(
            f"missing {exc.name}: run this with the project venv, "
            "/home/ryan/Repos/Hexapod/.venv/bin/python"
        ) from exc

    rng = np.random.default_rng(seed)
    ys = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]

    # A lit room: bright toward one corner, with a slow diagonal falloff.
    base = 70.0 + 120.0 * (1.0 - ys) * (0.35 + 0.65 * xs)
    frame = np.repeat(base[:, :, None], 3, axis=2)
    frame[:, :, 0] *= 1.00 + 0.10 * float(rng.random())   # a seeded white balance
    frame[:, :, 1] *= 0.96 + 0.08 * float(rng.random())
    frame[:, :, 2] *= 0.88 + 0.16 * float(rng.random())

    # A handful of flat-ish objects, seeded position/size/colour.
    for _ in range(7):
        bw = int(rng.integers(width // 12, width // 3))
        bh = int(rng.integers(height // 10, height // 2))
        x0 = int(rng.integers(0, max(1, width - bw)))
        y0 = int(rng.integers(0, max(1, height - bh)))
        colour = rng.integers(25, 225, size=3).astype(np.float32)
        shade = np.linspace(0.82, 1.12, bh, dtype=np.float32)[:, None, None]
        frame[y0:y0 + bh, x0:x0 + bw, :] = colour[None, None, :] * shade

    # Soft banding + mild grain: JPEG-friendly, unlike white noise.
    frame += 6.0 * np.sin(24.0 * xs + 3.0 * float(rng.random()))[:, :, None]
    frame += rng.normal(0.0, 2.5, size=frame.shape).astype(np.float32)

    # The signature patch: makes the content hash differ even if everything
    # above somehow collided.
    sig = rng.integers(0, 256, size=(8, 8, 3)).astype(np.float32)
    frame[0:8, 0:8, :] = sig

    array = np.clip(frame, 0, 255).astype("uint8")
    buffer = __import__("io").BytesIO()
    # gist.py:_downscale_jpeg_pillow -- format JPEG, quality 85, optimize=True.
    Image.fromarray(array).save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def data_url(jpeg: bytes) -> str:
    """gist.py:447 / camera.py:273, exactly."""
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


# ---------------------------------------------------------------- prompt building
def nonce_text(rng: random.Random) -> str:
    return "%016x%016x" % (rng.getrandbits(64), rng.getrandbits(64))


def padding_words(rng: random.Random, count: int) -> str:
    if count <= 0:
        return ""
    out = []
    for _ in range(count):
        out.append(rng.choice(SYLL_A) + rng.choice(SYLL_B))
    return " ".join(out)


def build_messages(arm: str, nonce: str, pad: str, url: str | None) -> list[dict]:
    """The describe's shape, with a unique nonce ahead of the image.

    Order is deliberate: system (shared, cacheable, ~60 tokens), then the user
    turn whose FIRST characters are the nonce, then the padding, then the
    question, and only then the image part. Everything from the nonce onward --
    the image included -- is forced to re-prefill on every request.
    """
    pieces = ["session " + nonce + "."]
    if pad:
        pieces.append("Context notes: " + pad + ".")
    pieces.append(QUESTION)
    text = "\n".join(pieces)
    if url is None:
        return [
            {"role": "system", "content": DESCRIBE_SYSTEM},
            {"role": "user", "content": [{"type": "text", "text": text}]},
        ]
    return [
        {"role": "system", "content": DESCRIBE_SYSTEM},
        {"role": "user", "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": url}},
        ]},
    ]


# ---------------------------------------------------------------- HTTP
class Engine:
    """One connection-per-call client, stdlib only, mirroring gist.TierBClient."""

    def __init__(self, base_url: str, model: str, key_env: str = "", timeout_s: float = 120.0):
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme not in ("http", "https"):
            raise SystemExit(f"--base-url must be http:// or https://, got {base_url!r}")
        self.scheme = parsed.scheme
        self.host = parsed.hostname or "127.0.0.1"
        self.port = parsed.port or (443 if parsed.scheme == "https" else 80)
        self.root = parsed.path.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.key_env = key_env
        self._key = os.environ.get(key_env, "") if key_env else ""
        if key_env and not self._key:
            raise SystemExit(
                f"--key-env {key_env} was given but ${key_env} is not set in this "
                "environment. Export it first (see the docstring); its value is "
                "never printed or written by this script."
            )

    @property
    def authenticated(self) -> bool:
        return bool(self._key)

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._key:
            headers["Authorization"] = "Bearer " + self._key
        return headers

    def call(self, method: str, path: str, body: dict | None = None,
             timeout_s: float | None = None) -> tuple[int, object, bytes]:
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        cls = http.client.HTTPSConnection if self.scheme == "https" else http.client.HTTPConnection
        conn = cls(self.host, self.port, timeout=timeout_s or self.timeout_s)
        try:
            conn.request(method, self.root + path, body=payload, headers=self._headers())
            response = conn.getresponse()
            raw = response.read()
            status = response.status
        except OSError as exc:
            raise EngineDown(
                f"{method} {self.scheme}://{self.host}:{self.port}{self.root}{path} "
                f"could not be reached: {type(exc).__name__}: {exc}"
            ) from exc
        finally:
            conn.close()
        try:
            parsed = json.loads(raw) if raw else None
        except ValueError:
            parsed = None
        return status, parsed, raw

    def chat(self, messages: list[dict], max_tokens: int) -> tuple[int, object, bytes]:
        body = {
            "model": self.model,
            "messages": messages,
            "priority": PRIORITY,
            "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": max_tokens,
        }
        return self.call("POST", "/v1/chat/completions", body)

    def tokenize_messages(self, messages: list[dict]) -> int | None:
        """vLLM's /tokenize, if this build exposes it and accepts chat messages."""
        for path in ("/tokenize", "/v1/tokenize"):
            try:
                status, parsed, _ = self.call(
                    "POST", path, {"model": self.model, "messages": messages}, timeout_s=60.0)
            except EngineDown:
                raise
            if status == 200 and isinstance(parsed, dict):
                count = parsed.get("count")
                if isinstance(count, int):
                    return count
                tokens = parsed.get("tokens")
                if isinstance(tokens, list):
                    return len(tokens)
        return None


# ---------------------------------------------------------------- usage helpers
def usage_of(parsed: object) -> dict:
    if not isinstance(parsed, dict):
        return {}
    usage = parsed.get("usage")
    return usage if isinstance(usage, dict) else {}


def cached_tokens_of(usage: dict):
    details = usage.get("prompt_tokens_details")
    if isinstance(details, dict) and "cached_tokens" in details:
        return details.get("cached_tokens")
    return usage.get("cached_tokens")


# ---------------------------------------------------------------- calibration
def calibrate_pad(engine: Engine | None, arm: str, url: str | None, target: int,
                  rng: random.Random, notes: list[str]) -> int:
    """How many padding words this arm needs to land near `target` prompt tokens.

    Measured against the engine's OWN tokenizer via /tokenize where possible --
    including the image, whose token cost we cannot guess. Falls back to a stated
    heuristic, and the per-request `prompt_tokens` column always tells the truth
    afterwards either way.
    """
    if target <= 0:
        return 0

    def count(words: int) -> int | None:
        messages = build_messages(arm, nonce_text(rng), padding_words(rng, words), url)
        if engine is None:
            return None
        return engine.tokenize_messages(messages)

    base = count(0)
    if base is None:
        # No /tokenize (or it refuses multimodal). ~1.15 tokens per padded word is
        # the conservative assumption for this vocabulary; the image's own tokens
        # are unknown, so an IMG arm will simply overshoot `target` by that amount.
        notes.append(
            f"{arm}: no /tokenize measurement (dry run, or this build does not expose "
            "it) -- padding sized by heuristic (1.15 tok/word) and the image's token "
            "cost is NOT accounted for. Read usage.prompt_tokens in the table for what "
            "actually happened."
        )
        return max(0, int(round((target - 90) / 1.15)))

    probe_words = 400
    probed = count(probe_words)
    if probed is None or probed <= base:
        notes.append(f"{arm}: /tokenize gave no usable padding slope; using 1.15 tok/word.")
        per_word = 1.15
    else:
        per_word = (probed - base) / float(probe_words)
    words = max(0, int(round((target - base) / per_word)))

    for _ in range(3):                      # refine; it converges in one or two
        got = count(words)
        if got is None:
            break
        drift = target - got
        if abs(drift) <= 12:
            notes.append(f"{arm}: padded to {words} words -> {got} tokens by /tokenize "
                         f"(base {base}, {per_word:.3f} tok/word).")
            return words
        words = max(0, words + int(round(drift / per_word)))
    notes.append(f"{arm}: padding settled at {words} words (base {base}, "
                 f"{per_word:.3f} tok/word); /tokenize did not converge within 12 tokens.")
    return words


# ---------------------------------------------------------------- the probe
def gate(pid: int, start_rss_kb: int, floor_kb: int, ceiling_kb: int) -> tuple[int, int]:
    """Both hard stops, checked together. Returns (rss_kb, mem_available_kb)."""
    mem_available = read_mem_available_kb()
    if mem_available < floor_kb:
        raise SafetyStop(
            f"MemAvailable is {mem_available/KIB/KIB:.2f} GiB, below the "
            f"{floor_kb/KIB/KIB:.2f} GiB floor. The box has an 11 GiB floor rule. Stopping."
        )
    rss = read_status_kb(pid, "RssAnon")
    grown = rss - start_rss_kb
    if grown > ceiling_kb:
        raise SafetyStop(
            f"EngineCore RssAnon has grown {grown} kB ({grown/KIB:.1f} MiB) since the "
            f"probe started, over the {ceiling_kb/KIB:.0f} MiB ceiling. Stopping."
        )
    return rss, mem_available


def run_arm(arm: str, args, engine: Engine, rows: list[dict], pad_words: int,
            start_rss_kb: int, floor_kb: int, ceiling_kb: int, rng: random.Random) -> None:
    same_jpeg = make_jpeg(args.width, args.height, seed=args.seed + 900_000) \
        if arm == "IMG-SAME" else None
    same_url = data_url(same_jpeg) if same_jpeg is not None else None

    for i in range(args.iters):
        if arm == "IMG-DISTINCT":
            jpeg = make_jpeg(args.width, args.height, seed=args.seed + 1000 * (i + 1) + i)
            url = data_url(jpeg)
        elif arm == "IMG-SAME":
            jpeg, url = same_jpeg, same_url
        else:
            jpeg, url = None, None

        nonce = nonce_text(rng)
        messages = build_messages(arm, nonce, padding_words(rng, pad_words), url)

        rss_before, mem_avail = gate(args.pid, start_rss_kb, floor_kb, ceiling_kb)
        t0 = time.monotonic()
        status, parsed, raw = engine.chat(messages, args.max_tokens)
        wall = time.monotonic() - t0
        rss_after = read_status_kb(args.pid, "RssAnon")

        usage = usage_of(parsed)
        row = {
            "arm": arm,
            "i": i,
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "http_status": status,
            "wall_s": round(wall, 4),
            "prompt_tokens": usage.get("prompt_tokens"),
            "cached_tokens": cached_tokens_of(usage),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "rss_anon_before_kb": rss_before,
            "rss_anon_after_kb": rss_after,
            "delta_kb": rss_after - rss_before,
            "mem_available_kb": mem_avail,
            "image_sha256": hashlib.sha256(jpeg).hexdigest() if jpeg else None,
            "image_bytes": len(jpeg) if jpeg else 0,
            "image_wh": [args.width, args.height] if jpeg else None,
            "data_url_chars": len(url) if url else 0,
            "nonce": nonce,
            "pad_words": pad_words,
            "first_request_of_probe": (arm == args.order[0] and i == 0),
            "error": None,
        }

        if status != 200:
            row["error"] = raw[:400].decode("utf-8", "replace")
            rows.append(row)
            raise EngineDown(
                f"{arm}[{i}]: engine answered HTTP {status}, not 200. Body: "
                f"{row['error']}\nStopping -- a non-200 records no prefill, and a "
                "zero delta from it would be a lie."
            )
        if not usage:
            row["error"] = "200 with no usage block"
            rows.append(row)
            raise EngineDown(
                f"{arm}[{i}]: HTTP 200 but the response carried no `usage`. "
                "Refusing to continue with untrustworthy token counts."
            )

        # Second read after the inter-request gap: some of the growth may land
        # slightly late. `delta_kb` stays the primary figure; this is the check.
        if args.gap > 0:
            time.sleep(args.gap)
        settled = read_status_kb(args.pid, "RssAnon")
        row["rss_anon_settled_kb"] = settled
        row["settled_delta_kb"] = settled - rss_before
        rows.append(row)

        print(f"  {arm}[{i}] {status} {wall:6.2f}s  prompt={usage.get('prompt_tokens')} "
              f"cached={cached_tokens_of(usage)}  RssAnon {rss_before} -> {rss_after} "
              f"(delta {rss_after - rss_before:+d} kB, settled {settled - rss_before:+d} kB)",
              flush=True)


# ---------------------------------------------------------------- reporting
def summarise(rows: list[dict], order: tuple[str, ...]) -> str:
    lines = []
    lines.append("")
    lines.append("=" * 78)
    lines.append("PER-REQUEST RssAnon DELTAS (kB) -- the exact values, unrounded")
    lines.append("=" * 78)
    for arm in order:
        arm_rows = [r for r in rows if r["arm"] == arm]
        if not arm_rows:
            lines.append(f"\n{arm}: no requests completed.")
            continue
        deltas = [r["delta_kb"] for r in arm_rows]
        settled = [r.get("settled_delta_kb") for r in arm_rows]
        nonzero = [d for d in deltas if d != 0]
        lines.append("")
        lines.append(f"{arm}  n={len(arm_rows)}")
        lines.append("  immediate: " + " ".join(f"{d:+d}" for d in deltas))
        if any(s is not None for s in settled):
            lines.append("  settled  : " + " ".join(
                ("n/a" if s is None else f"{s:+d}") for s in settled))
        total = sum(deltas)
        lines.append(f"  total {total} kB ({total/KIB:.2f} MiB)   "
                     f"mean {total/len(deltas):.1f} kB   non-zero {len(nonzero)}/{len(deltas)}")
        if nonzero:
            counts: dict[int, int] = {}
            for d in nonzero:
                counts[d] = counts.get(d, 0) + 1
            spread = ", ".join(f"{value} x{n}" for value, n in sorted(counts.items()))
            lines.append(f"  distinct non-zero deltas: {spread}")
            g = 0
            for d in nonzero:
                g = math.gcd(g, abs(d))
            lines.append(f"  gcd(non-zero) = {g} kB"
                         + ("   <- the observed 24484 kB step is a multiple of it"
                            if g and 24484 % g == 0 else ""))
        toks = [r["prompt_tokens"] for r in arm_rows if r["prompt_tokens"] is not None]
        cached = [r["cached_tokens"] for r in arm_rows if r["cached_tokens"] is not None]
        if toks:
            lines.append(f"  prompt_tokens: min {min(toks)} max {max(toks)}"
                         + (f"   cached_tokens: min {min(cached)} max {max(cached)}" if cached else
                            "   cached_tokens: not reported"))
        if arm.startswith("IMG"):
            hashes = {r["image_sha256"] for r in arm_rows}
            sizes = [r["image_bytes"] for r in arm_rows]
            lines.append(f"  distinct image hashes: {len(hashes)}/{len(arm_rows)}   "
                         f"jpeg bytes {min(sizes)}..{max(sizes)}")

    lines.append("")
    lines.append("-" * 78)
    lines.append("HOW TO READ IT: all three arms carry a unique nonce, so no arm is")
    lines.append("riding the prefix cache (check cached_tokens above -- it should be")
    lines.append("~0, or at most the shared system prompt). IMG-DISTINCT and IMG-SAME")
    lines.append("therefore differ in exactly one thing: whether the image bytes repeat.")
    lines.append("  every arm steps          -> any uncached prefill grows the engine.")
    lines.append("  both IMG arms step, TEXT flat -> the image path, not image content.")
    lines.append("  IMG-DISTINCT steps, IMG-SAME quiet, TEXT flat -> content-hashed and retained.")
    lines.append("-" * 78)
    return "\n".join(lines)


# ---------------------------------------------------------------- dry run
def dry_run(args, pad: dict, rng: random.Random, notes: list[str]) -> None:
    print("DRY RUN -- nothing is sent to the engine.\n")
    print(f"target      : {args.base_url}/v1/chat/completions   model={args.model!r}")
    print(f"auth        : " + (f"Authorization: Bearer ***redacted, from ${args.key_env}***"
                               if args.key_env else "none (no --key-env given)"))
    print(f"body shape  : model / messages / priority={PRIORITY} / "
          f"chat_template_kwargs={{'enable_thinking': False}} / max_tokens={args.max_tokens}")
    print(f"arms        : {' -> '.join(args.order)}, {args.iters} requests each, "
          f"sequential, {args.gap}s between requests, {args.settle}s between arms")
    print(f"frame       : {args.width}x{args.height} JPEG q{args.quality}, "
          f"data:image/jpeg;base64,...  (no `detail` field -- the real describe sends none)")
    print(f"pid watched : {args.pid}  ({describe_pid(args.pid).get('comm') or 'not readable here'})")
    print(f"out         : {args.out}")
    print(f"floors      : MemAvailable >= {args.min_mem_avail_gib} GiB, "
          f"RssAnon growth ceiling {args.max_total_mib} MiB")
    for note in notes:
        print(f"note        : {note}")
    print()

    for arm in args.order:
        print("=" * 78)
        print(f"ARM {arm}   pad_words={pad[arm]}")
        print("=" * 78)
        same = make_jpeg(args.width, args.height, seed=args.seed + 900_000) \
            if arm == "IMG-SAME" else None
        for i in range(min(args.iters, 3 if args.iters > 3 else args.iters)):
            if arm == "IMG-DISTINCT":
                jpeg = make_jpeg(args.width, args.height, seed=args.seed + 1000 * (i + 1) + i)
            elif arm == "IMG-SAME":
                jpeg = same
            else:
                jpeg = None
            url = data_url(jpeg) if jpeg else None
            messages = build_messages(arm, nonce_text(rng), padding_words(rng, pad[arm]), url)
            shown = json.loads(json.dumps(messages))
            for part in shown[1]["content"]:
                if part.get("type") == "text":
                    text = part["text"]
                    part["text"] = (text[:180] + f" ...[{len(text)} chars total]..."
                                    if len(text) > 200 else text)
                if part.get("type") == "image_url":
                    part["image_url"]["url"] = (
                        f"data:image/jpeg;base64,<{len(url) - 23} b64 chars, "
                        f"{len(jpeg)} jpeg bytes, sha256 {hashlib.sha256(jpeg).hexdigest()[:16]}>")
            print(f"--- request {i} ---")
            print(json.dumps({"model": args.model, "messages": shown, "priority": PRIORITY,
                              "chat_template_kwargs": {"enable_thinking": False},
                              "max_tokens": args.max_tokens}, indent=2)[:2600])
            print()
        if args.iters > 3:
            print(f"... {args.iters - 3} more requests of the same shape "
                  f"(fresh nonce each; "
                  + ("a NEW image each" if arm == "IMG-DISTINCT" else
                     "the SAME image bytes each" if arm == "IMG-SAME" else "no image")
                  + ").\n")


# ---------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Task 68: image-specific vs any-uncached-prefill host-memory growth.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--iters", type=int, default=8, help="requests per arm")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--model", default="qwen3.8-flash-next")
    parser.add_argument("--pid", type=int, default=4159982, help="VLLM::EngineCore host pid")
    parser.add_argument("--dry-run", action="store_true",
                        help="print exactly what would be sent; send nothing")
    parser.add_argument("--out", default="",
                        help="raw JSON rows (default: /home/ryan/bench-archive/68/mm_probe-<UTC>.json)")
    parser.add_argument("--order", default=",".join(ARMS),
                        help="arm order; a second pass with img-same first rules out "
                             "a one-time warmup allocation")
    parser.add_argument("--max-tokens", type=int, default=8,
                        help="decode length -- small on purpose; we measure prefill")
    parser.add_argument("--match-tokens", type=int, default=2300,
                        help="pad every arm to about this many prompt tokens; 0 disables padding")
    parser.add_argument("--width", type=int, default=FRAME_W)
    parser.add_argument("--height", type=int, default=FRAME_H)
    parser.add_argument("--quality", type=int, default=JPEG_QUALITY)
    parser.add_argument("--gap", type=float, default=1.5, help="seconds between requests")
    parser.add_argument("--settle", type=float, default=20.0, help="seconds between arms")
    parser.add_argument("--timeout", type=float, default=120.0, help="per-request HTTP timeout")
    parser.add_argument("--seed", type=int, default=6801)
    parser.add_argument("--key-env", default="",
                        help="NAME of an env var holding the bearer token; its value is "
                             "never printed or written")
    parser.add_argument("--min-mem-avail-gib", type=float, default=11.5,
                        help="hard floor: refuse to start, and abort mid-run, below this")
    parser.add_argument("--max-total-mib", type=float, default=400.0,
                        help="hard ceiling on RssAnon growth since start; abort past it")
    parser.add_argument("--force-pid", action="store_true",
                        help="watch --pid even if it does not look like the EngineCore")
    args = parser.parse_args(argv)

    order = tuple(a.strip().upper() for a in args.order.split(",") if a.strip())
    unknown = [a for a in order if a not in ARMS]
    if unknown or not order:
        parser.error(f"--order must be a comma list of {ARMS}; got {order}")
    args.order = order

    if not args.out:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        args.out = f"/home/ryan/bench-archive/68/mm_probe-{stamp}.json"
    if os.path.abspath(args.out).startswith("/home/ryan/Repos/Hexapod/bench/"):
        parser.error("--out must not land under bench/ in the repo (5 MB rule). "
                     "Use /home/ryan/bench-archive/68/.")

    floor_kb = int(args.min_mem_avail_gib * KIB * KIB)
    ceiling_kb = int(args.max_total_mib * KIB)

    # ---- pre-flight: memory floor, then the pid, then the engine itself.
    mem_avail = read_mem_available_kb()
    print(f"pre-flight: MemAvailable {mem_avail/KIB/KIB:.2f} GiB "
          f"(floor {args.min_mem_avail_gib} GiB)")
    if mem_avail < floor_kb:
        print(f"REFUSING TO RUN: MemAvailable {mem_avail/KIB/KIB:.2f} GiB is below the "
              f"{args.min_mem_avail_gib} GiB floor.", file=sys.stderr)
        return 3

    info = describe_pid(args.pid)
    looks_right = "EngineCore" in (info["comm"] + info["cmdline"]) or \
                  "VLLM" in (info["comm"] + info["cmdline"])
    if args.dry_run:
        print(f"pre-flight: pid {args.pid} comm={info['comm']!r} "
              + ("(looks like the EngineCore)" if looks_right else "(NOT recognised)"))
    elif not looks_right and not args.force_pid:
        print(f"REFUSING TO RUN: pid {args.pid} has comm={info['comm']!r} and does not look "
              "like VLLM::EngineCore. Measuring the wrong process would produce a "
              "confident wrong answer. Pass --force-pid only if you are certain.",
              file=sys.stderr)
        return 4

    rng = random.Random(args.seed)
    notes: list[str] = []
    engine: Engine | None = None

    if not args.dry_run:
        engine = Engine(args.base_url, args.model, args.key_env, args.timeout)
        status, parsed, raw = engine.call("GET", "/v1/models", None, timeout_s=30.0)
        if status in (401, 403):
            raise EngineDown(
                f"the engine answered HTTP {status} to GET /v1/models: it wants auth. "
                "Export the key into one env var and pass --key-env NAME "
                "(see the docstring). Nothing was sent to the model."
            )
        if status != 200:
            raise EngineDown(f"GET /v1/models answered HTTP {status}: "
                             f"{raw[:300].decode('utf-8', 'replace')}")
        served = []
        if isinstance(parsed, dict):
            served = [m.get("id") for m in parsed.get("data", []) if isinstance(m, dict)]
        print(f"pre-flight: engine up, serving {served}")
        if served and args.model not in served:
            raise EngineDown(
                f"model {args.model!r} is not among the served ids {served}. "
                "Fix --model rather than measuring a model nobody asked about."
            )
        print(f"pre-flight: auth {'ON (from $%s)' % args.key_env if engine.authenticated else 'not used'}")

    # ---- padding calibration, per arm (the IMG arms include the image's own tokens).
    # The calibration frame is deliberately a seed NO ARM EVER SENDS. /tokenize runs
    # the multimodal preprocessor, which could plausibly populate the very
    # content-keyed cache this probe is hunting; calibrating on IMG-SAME's own frame
    # would mean its "first sighting" had already happened, and the arm would look
    # quiet for the wrong reason.
    calib_url = data_url(make_jpeg(args.width, args.height, seed=args.seed + 123_456_789))
    pad = {}
    for arm in args.order:
        pad[arm] = calibrate_pad(engine, arm, None if arm == "TEXT" else calib_url,
                                 args.match_tokens, rng, notes)
    for note in notes:
        print("calib: " + note)

    if args.dry_run:
        dry_run(args, pad, rng, notes)
        return 0

    # Calibration touched the engine (/tokenize). Let it settle BEFORE the baseline
    # read, so nothing calibration did is attributed to arm one.
    if args.settle > 0:
        pre = read_status_kb(args.pid, "RssAnon")
        print(f"\nsettling {args.settle}s after calibration before the baseline read")
        time.sleep(args.settle)
        post = read_status_kb(args.pid, "RssAnon")
        print(f"calibration drift: {post - pre:+d} kB")

    start_rss = read_status_kb(args.pid, "RssAnon")
    print(f"\nbaseline: EngineCore RssAnon {start_rss} kB ({start_rss/KIB:.1f} MiB)")
    print(f"plan: {' -> '.join(args.order)}, {args.iters} each, sequential.\n")

    rows: list[dict] = []
    aborted = None
    try:
        for index, arm in enumerate(args.order):
            if index:
                before = read_status_kb(args.pid, "RssAnon")
                print(f"  ... settling {args.settle}s between arms")
                time.sleep(args.settle)
                after = read_status_kb(args.pid, "RssAnon")
                print(f"  settle drift: {after - before:+d} kB")
            print(f"ARM {arm}  (pad {pad[arm]} words)")
            run_arm(arm, args, engine, rows, pad[arm], start_rss, floor_kb, ceiling_kb, rng)
    except (SafetyStop, EngineDown) as exc:
        aborted = f"{type(exc).__name__}: {exc}"
        print(f"\n!! ABORTED -- {aborted}\n", file=sys.stderr)
    except KeyboardInterrupt:
        aborted = "KeyboardInterrupt"
        print("\n!! interrupted; writing what we have\n", file=sys.stderr)

    end_rss = read_status_kb(args.pid, "RssAnon")
    payload = {
        "meta": {
            "script": os.path.abspath(__file__),
            "task": 68,
            "box": "gx10-1",
            "started_utc": rows[0]["ts"] if rows else None,
            "finished_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "base_url": args.base_url,
            "model": args.model,
            "pid": args.pid,
            "pid_comm": info["comm"],
            "iters": args.iters,
            "order": list(args.order),
            "pad_words": pad,
            "match_tokens": args.match_tokens,
            "max_tokens": args.max_tokens,
            "frame": {"width": args.width, "height": args.height, "quality": args.quality,
                      "encoder": "Pillow (no cv2 in this venv)", "detail_field": None},
            "gap_s": args.gap, "settle_s": args.settle, "seed": args.seed,
            "auth_env_name": args.key_env or None,
            "rss_anon_start_kb": start_rss,
            "rss_anon_end_kb": end_rss,
            "rss_anon_growth_kb": end_rss - start_rss,
            "min_mem_avail_gib": args.min_mem_avail_gib,
            "max_total_mib": args.max_total_mib,
            "calibration_notes": notes,
            "aborted": aborted,
        },
        "rows": rows,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1)
        handle.write("\n")

    print(summarise(rows, args.order))
    print(f"\nEngineCore RssAnon over the whole probe: {start_rss} -> {end_rss} kB "
          f"({end_rss - start_rss:+d} kB, {(end_rss - start_rss)/KIB:+.2f} MiB)")
    print(f"raw rows: {args.out}")
    if aborted:
        print(f"ABORTED: {aborted}", file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EngineDown, SafetyStop) as exc:
        print(f"\nFATAL {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
