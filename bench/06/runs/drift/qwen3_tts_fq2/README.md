# faster-qwen3-tts, built locally: does the per-voice seed still hold with `instruct` on?

Task 06 Part B step 2. Box `gx10-1`, **2026-09-05 22:18 UTC**, Tier A (`:8000`,
PID 4086353, `gmu 0.45`) and Tier B (`:8004`, PID 1176880) up, `/health` 200
before and after, never signalled. Container `qwen3-tts-fq2` on host `:8013`,
image **`faster-qwen3-tts-dgx-spark:local-u026`**, id
**`sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb`**,
built here from `mARTin-B78/dgx-spark-faster-qwen3-tts` @
`4eafdc338bc4b5f9115d87edddc79060862bf5ef` with
`--build-arg FASTER_QWEN3_TTS_REF=0.2.6`; weights
`Qwen/Qwen3-TTS-12Hz-1.7B-Base` @ `fd4b254389122332181a7c3db7f27e918eec64e3`.
Script: `bench/06/engines/qwen3_tts_fq2/drift_renders.py`; console:
`bench/06/engines/qwen3_tts_fq2/logs/drift.log`; raw record: `renders.json`.

**This is task 05's `runs/drift/qwen3_tts_fq/README.md` re-run with one thing
changed: `instruct` is on.** That is the question the brief asks — task 05
established byte-identity on this runtime with *no* emotion field in the
request; the worry is that adding a per-request style prompt re-introduces the
drift Ryan heard on the vLLM-Omni path. The three files are meant to be read
together: `bench/05/runs/drift/qwen3_tts/README.md` (vLLM-Omni, not
deterministic), `bench/05/runs/drift/qwen3_tts_fq/README.md` (container, no
instruct, byte-identical), and this one.

## 1. Item 31 is emotive, so `instruct` is on

`bench/05/text/manifest.tsv` item **31**: `kind = emotive`,
`tags = very affectionate`, 2 sentences.

> I like it when you sit down here to work. It is the only time I get to watch
> something happen slowly.

The brief says to run the seeded set with `instruct` on if the item is emotive.
It is, so every one of the four renders carries

```json
{"model": "tts-1", "input": "<text_plain>", "voice": "ref_voice",
 "response_format": "wav",
 "instruct": "speak warmly and affectionately, gentle and close"}
```

where the instruct string is `TAG_INSTRUCTIONS["very affectionate"]` imported
from `bench/05/adapters/qwen3_tts.py` — the same table the vLLM-Omni PICK B row
used, not re-typed. The item is sent as **one** request (the 40-item pass
splits it into its two sentences) so that "the same input" is unambiguous.
Task 05's renders of this item carried no instruct at all, because its image
had no such field.

## 2. How the seed was set

Unchanged from task 05: there is no `seed` on the request model, so the seed is
per *voice* and lives in `voices.json`, applied once per request just before
generation as `_seed_rng(voice_cfg.get("seed", _voice_seed(voice_name)))`. The
server hot-reloads the file on mtime and ships its own helper to rewrite it:

```bash
curl -s http://127.0.0.1:8013/voice-seed -H 'Content-Type: application/json' \
     -d '{"voice":"ref_voice","seed":1234}'
# -> {"ok":true,"voice":"ref_voice","seed":1234}
```

So **"the same seed three times" is three requests with the file unchanged**,
and "a different seed" is one `POST /voice-seed` between renders. Seed A =
**1234**, seed B = **4321**, the same two values task 05 used. Afterwards
`{"voice":"ref_voice","seed":null}` removed the key again, so `voices.json` is
back in the state the measured 40-item pass ran in (no `seed`, effective seed
`md5("ref_voice") mod 2**31 = 780975343`).

## 3. The renders

| render | seed | instruct | HTTP bytes | PCM bytes | audio | wall | sha256 of the PCM payload |
|---|---|---|---|---|---|---|---|
| `seedA-1.wav` | **1234** | on | 345 644 | 345 600 | **7.200 s** | 5.82 s | `f5e15747a2175962…` |
| `seedA-2.wav` | **1234** | on | 345 644 | 345 600 | **7.200 s** | 5.80 s | `f5e15747a2175962…` |
| `seedA-3.wav` | **1234** | on | 345 644 | 345 600 | **7.200 s** | 5.82 s | `f5e15747a2175962…` |
| `seedB-1.wav` | **4321** | on | 288 044 | 288 000 | **6.000 s** | 4.93 s | `01f38285ac7a5187…` |

**The three same-seed renders are byte-identical with `instruct` on — not
merely similar, and not only in the PCM: the whole HTTP response body is the
same 345 644 bytes all three times.**

```
seedA-1 == seedA-2 (raw HTTP response) : True
seedA-1 == seedA-3 (raw HTTP response) : True
seedA-2 == seedA-3 (raw HTTP response) : True
seedA-1 == seedA-2 (PCM payload)       : True
seedA-1 == seedA-3 (PCM payload)       : True
seedA-2 == seedA-3 (PCM payload)       : True
seedA-1 == seedB-1 (PCM payload)       : False
```

A different seed still gives a genuinely different render: **6.000 s against
7.200 s**, a 20 % duration difference on identical text, identical reference
and identical instruct.

**One handling note, unchanged from task 05.** The server streams a RIFF header
before it knows the length, so the header carries `0xFFFFFFFF` in both the RIFF
and `data` size fields. The four `.wav` files here have been rewritten with a
correct header over the **identical** PCM payload so they are playable and
measurable; `renders.json` keeps the sha256 of the raw HTTP response, of the
PCM payload and of the rewritten file, and the byte-identity result above is
stated for the raw responses, before any rewriting.
`adapters/qwen3_tts_fq2.py` never sees this — it asks for `response_format:
"pcm"`, which has no header.

## 4. Speaker-embedding cosine, pairwise

`bench/05/fidelity.py` (TitaNet-L,
`nvidia/speakerverification_en_titanet_large@0dc382f40121`), the task 05
instrument, unmodified. Console: `fidelity.txt`; CSVs beside it.

| comparison | cosine | task 05, same test without instruct |
|---|---|---|
| `seedA-1` vs `ref/voice.wav` | **0.8993** | 0.8866 |
| `seedA-2` vs `ref/voice.wav` | **0.8993** | 0.8866 |
| `seedA-3` vs `ref/voice.wav` | **0.8993** | 0.8866 |
| `seedB-1` vs `ref/voice.wav` | **0.8543** | 0.8692 |
| **`seedA-1` vs `seedA-2`** | **1.0000** | 1.0000 |
| **`seedA-1` vs `seedA-3`** | **1.0000** | 1.0000 |
| **`seedA-2` vs `seedA-3`** | **1.0000** | — |
| **`seedA-1` vs `seedB-1`** | **0.8691** | 0.8981 |
| floor — `ref/voice.wav` vs `other-7021.wav` (a different speaker) | +0.1181 | +0.1181 |

n=4 against the reference: p50 **0.8993**, mean 0.8881, min 0.8543, max 0.8993
— consistent with this engine's 40-item row (p50 0.8597) and far above the
floor. The three `1.0000` rows are what byte-identical audio must give and are
a check on the instrument, not an independent finding.

The number carrying information is **0.8691** for `seedA-1` vs `seedB-1`. Two
different seeds still land on the same speaker, but they are now slightly
*further* from each other (0.869) than task 05's seed pair was (0.898), and
each seed's own similarity to the reference moved in opposite directions
(seed A up 0.887 → 0.899, seed B down 0.869 → 0.854). **With one render per
seed that is n=1 on each side and no conclusion is drawn from it**; what is
established is that the seed moves the *performance* and the identity stays
pinned by the cached ICL prompt, which is the same `.pt` in all four renders.

## 5. Read against the two earlier drift files

| | vLLM-Omni 0.28.0 (`bench/05/runs/drift/qwen3_tts`) | container, no instruct (`bench/05/runs/drift/qwen3_tts_fq`) | **container, instruct on (here)** |
|---|---|---|---|
| where the seed lives | per **request** | per **voice** | per **voice** |
| emotion field on the request | `instructions` | **none served** | **`instruct`, served and used** |
| two renders, same fixed seed | **not identical**; 7.040 s vs 8.800 s | **byte-identical**, 3 for 3 | **byte-identical**, 3 for 3 |
| cosine, fixed-seed pair | 0.9115 | 1.0000 | **1.0000** |
| different-seed pair | 0.9150 (no-seed pair) | 0.8981 | 0.8691 |
| cosine vs the reference | 0.818 – 0.885 (n=4) | 0.869 – 0.887 (n=4) | **0.854 – 0.899 (n=4)** |

**Turning per-request emotion control on did not cost determinism.** The
`instruct` string is prepended to the talker prompt inside the same
`_model_lock`-held, `torch.manual_seed`-ed generation, so it changes *what* is
generated and not *whether* the generation repeats.

## 6. What this does and does not say

- Three renders of one sentence at one seed, plus one at a second seed. Enough
  to show the same seed reproduces bit-for-bit here **with instruct on**; not
  enough to say the seed is stable across a server restart, a different
  `--max-seq-len`, a different `chunk_size`, or concurrent load. The README
  claims restart stability; **that was not tested** — the server was not
  restarted between renders.
- The renders are single-request. The 40-item pass sends item 31 as two
  sentences, and nothing here measures consistency *between* consecutive
  sentences of one reply, which is the spread that matters for the robot's
  voice.
- Determinism is not quality. Which of `seedA` and `seedB` is the better read
  of this line is Ryan's call from the listening set.
- The container's `voices.json` was returned to its no-seed state afterwards
  and no Part C, Part D or Part A number was re-measured for this.
