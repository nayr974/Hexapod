# faster-qwen3-tts: does the per-voice seed make a render reproducible?

Task 05, fifth engine. Box `gx10-1`, **2026-09-05 20:35 UTC**, Tier A (`:8000`,
PID 4086353, `gmu 0.45`) and Tier B (`:8004`, PID 1176880) up, `/health` 200
before and after, never signalled. Container `qwen3-tts-fq` on host `:8013`,
image `martinb78/faster-qwen3-tts-dgx-spark:latest-streaming` digest
**`sha256:0438723a00ff1968c045446ac371b8de8285291c0f2baed659c56b2b3a1316ed`**,
weights `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @
`fd4b254389122332181a7c3db7f27e918eec64e3` — **the same safetensors** the
vLLM-Omni PICK B row used. Raw record: `renders.json`; console:
`bench/05/engines/qwen3_tts_fq/logs/drift.log`.

This is the same question `runs/drift/qwen3_tts/README.md` asked of the
vLLM-Omni runtime, on the same weights, so the two files are meant to be read
together. **They reach opposite answers.**

## 1. How the seed is set — and it is not a request field

There is no `seed` on this server's request model. `GET /openapi.json` returns
`SpeechRequest.properties = ["input", "model", "response_format", "speed",
"voice"]` and nothing else, and the baked
`/app/examples/openai_server.py` (sha256 `92a0decb58045c41…`, 538 lines)
agrees.

The seed is **per voice**, applied once per request just before generation, in
both the streaming and the non-streaming paths (baked source lines 300 and
384):

```python
_seed_rng(voice_cfg.get("seed", _voice_seed(voice_name)))
```

with (lines 95–108)

```python
def _voice_seed(voice_name: str) -> int:
    return int(hashlib.md5(voice_name.encode()).hexdigest(), 16) % (2 ** 31)

def _seed_rng(seed: int) -> None:
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
```

So **there is no unseeded request on this engine.** A voice with no `seed` key
still gets `md5(voice_name) mod 2**31` — for this task's voice `ref_voice`,
**780975343**. That is the state the 40-item pass ran in.

**Changing the seed therefore means changing `voices.json`.** The server
hot-reloads that file on mtime (`resolve_voice()`), and this image serves the
repo's own helper for it, `POST /voice-seed`, which rewrites the file under a
lock. That is exactly what this test used:

```bash
curl -s http://127.0.0.1:8013/voice-seed -H 'Content-Type: application/json' \
     -d '{"voice":"ref_voice","seed":1234}'
# -> {"ok":true,"voice":"ref_voice","seed":1234}
```

After the four renders the seed key was removed again
(`{"voice":"ref_voice","seed":null}` → 200), so `config/voices.json` is back in
the state the measured pass ran in. Seed A = **1234**, seed B = **4321**.

## 2. The renders

Manifest item **31** (`bench/05/text/manifest.tsv`, emotive, tag
`very affectionate`, 2 sentences):

> I like it when you sit down here to work. It is the only time I get to watch
> something happen slowly.

This engine's `emotion_control` is **`none`** (§ the results file), so the pass
sent the tag-stripped form; these renders send the same thing — the manifest's
own `text_plain` — in **one** `POST /v1/audio/speech`, `response_format: "wav"`,
`voice: "ref_voice"`. (The harness splits the item into its two sentences; a
single request is used here so that "the same input" is unambiguous.)

| render | seed | source of seed | PCM bytes | audio | wall | sha256 of the PCM payload |
|---|---|---|---|---|---|---|
| `seedA-1.wav` | **1234** | `voices.json` | 295 680 | **6.160 s** | 4.56 s | `400948a5d3331ee4…` |
| `seedA-2.wav` | **1234** | `voices.json` | 295 680 | **6.160 s** | 4.55 s | `400948a5d3331ee4…` |
| `seedA-3.wav` | **1234** | `voices.json` | 295 680 | **6.160 s** | 4.54 s | `400948a5d3331ee4…` |
| `seedB-1.wav` | **4321** | `voices.json` | 345 600 | **7.200 s** | 5.27 s | `ebf7dd1aa2d54fd2…` |

**The three same-seed renders are byte-identical — not merely similar, and not
only in the PCM: the whole HTTP response body is the same 295 724 bytes with
the same sha256 `ebb1a294a3870737…` all three times.**

```
seedA-1 == seedA-2 (raw HTTP response) : True
seedA-1 == seedA-3 (raw HTTP response) : True
seedA-2 == seedA-3 (raw HTTP response) : True
seedA-1 == seedA-2 (PCM payload)       : True
seedA-1 == seedA-3 (PCM payload)       : True
seedA-1 == seedB-1 (PCM payload)       : False
```

A different seed gives a genuinely different render: 7.200 s against 6.160 s, a
**17 % duration difference**, on identical text and an identical reference.

**One handling note about the files on disk.** The server streams a RIFF header
before it knows the length, so the header it sends carries the placeholder
`0xFFFFFFFF` in both the RIFF and the `data` size fields — a naive reader calls
the file 89 478.485 s long. The four `.wav` files in this directory have been
rewritten with a correct header over the **identical** PCM payload so they are
playable and measurable; `renders.json` keeps the sha256 of the raw HTTP
response, of the PCM payload, and of the rewritten file, and the byte-identity
result above is stated for the raw responses, before any rewriting.
`adapters/qwen3_tts_fq.py` never sees this: it asks for `response_format: "pcm"`,
which has no header at all.

## 3. Speaker-embedding cosine, pairwise

`bench/05/fidelity.py` (TitaNet-L,
`nvidia/speakerverification_en_titanet_large@0dc382f40121`), the Part A
instrument, unmodified. Console: `fidelity.txt`; CSVs beside it.

```bash
PY=/home/ryan/venvs/nemo/bin/python
$PY bench/05/fidelity.py --ref bench/05/ref/voice.wav \
    --items bench/05/runs/drift/qwen3_tts_fq \
    --out bench/05/runs/drift/qwen3_tts_fq/fidelity-vs-ref.csv \
    --floor bench/05/ref/other-7021.wav
# pairwise: the other render becomes the --ref, --items is a dir holding one file
```

| comparison | cosine |
|---|---|
| `seedA-1` vs `ref/voice.wav` | **0.8866** |
| `seedA-2` vs `ref/voice.wav` | **0.8866** |
| `seedA-3` vs `ref/voice.wav` | **0.8866** |
| `seedB-1` vs `ref/voice.wav` | **0.8692** |
| **`seedA-1` vs `seedA-2`** | **1.0000** |
| **`seedA-1` vs `seedA-3`** | **1.0000** |
| **`seedA-1` vs `seedB-1`** | **0.8981** |
| floor — `ref/voice.wav` vs `other-7021.wav` (a different speaker) | +0.1181 |

n=4 against the reference: p50 0.8866, mean 0.8823, min 0.8692, max 0.8866 —
consistent with the fifth engine's Part C row (p50 0.8590 over 40 items) and
far above the floor.

The two `1.0000` rows are what byte-identical audio must give and are recorded
as a check on the instrument, not as an independent finding. The number that
carries information is **0.8981** for `seedA-1` vs `seedB-1`: two different
seeds still land on the same speaker — closer to each other (0.898) than either
is to the reference clip (0.887 / 0.869) — so the seed moves the *performance*,
not the *identity*. The identity is pinned by the cached ICL prompt, which is
the same `.pt` in all four renders.

**Two of the pairwise runs first failed and were retried.** With the container
still resident and `MemFree` at ~10.5 GiB, `fidelity.py` could not create a CUDA
context, verbatim:

```
CUDA context failed: AcceleratorError("CUDA error: out of memory
Search for `cudaErrorMemoryAllocation' in https://docs.nvidia.com/cuda/cuda-runtime-api/group__CUDART__TYPES.html for more information.
The CUDA driver logged these messages, which may provide useful details:
Returning 2 (CUDA_ERROR_OUT_OF_MEMORY) from cuDevicePrimaryCtxRetain
")
```

with `free -h` showing `Mem: 121Gi total / 84Gi used / 10Gi free`, `Swap: 12Gi
used`. This is task 04's CUDA-context finding again, from the other side: the
instrument is the thing that could not get a context. Both comparisons ran
first time after the container was stopped (`MemFree` 11.3 → 20.2 GiB). The
failure is kept in `fidelity.txt` above the retry.

## 4. Read against the vLLM-Omni runtime on the same weights

`runs/drift/qwen3_tts/README.md`, same model revision, same reference clip,
same instrument, same box, ~25 minutes earlier:

| | vLLM-Omni 0.28.0 (`runs/drift/qwen3_tts`) | faster-qwen3-tts container (here) |
|---|---|---|
| where the seed lives | per **request**, `seed` on the OpenAI body | per **voice**, `voices.json` / `POST /voice-seed` |
| default with no seed given | sampler free-runs | `md5(voice_name) mod 2**31` — still deterministic |
| two renders, same fixed seed | **not identical**; 7.040 s vs 8.800 s, a 25 % duration difference | **byte-identical**, three for three |
| cosine, fixed-seed pair | 0.9115 | **1.0000** |
| cosine, no-seed / different-seed pair | 0.9150 (no-seed pair) | 0.8981 (different-seed pair) |
| cosine vs the reference | 0.818 – 0.885 (n=4) | 0.869 – 0.887 (n=4) |

**On this box, at these configurations, `seed` does what its documentation says
on the container runtime and does not on vLLM-Omni.** Both statements are
observations about this box on 2026-09-05; neither was investigated further and
nothing was tuned to produce either.

## 5. What this does and does not say

- **Three renders of one sentence at one seed, plus one at a second seed.** It
  is enough to show that the same seed reproduces bit-for-bit here; it is not
  enough to say the seed is stable across a server restart, across a different
  `--max-seq-len`, or under concurrent load. The README claims restart
  stability (*"The same text yields the same audio across restarts"*); **that
  was not tested** — the server was not restarted between renders.
- The renders are single-request. The 40-item pass sends item 31 as two
  sentences, and nothing here measures consistency *between* consecutive
  sentences of one reply, which is the spread that matters for the robot's
  voice.
- Determinism is not quality. `seedB-1` and the `seedA` renders are both
  plausible reads of the same line; the seed decides which one you get, and
  which one is *better* is Ryan's call from the listening set, not this file's.
- No Part C or Part D number was re-measured for this, and the engine's
  `voices.json` was returned to its no-seed state afterwards.
