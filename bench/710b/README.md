# bench 710b: Parakeet TDT 0.6b v2 beside v3, on the onset ring

gx10-2, 2026-11-30, NeMo-Speech.cpp 0.1.0 (`nemo-speech-0.1.0-linux-aarch64-cuda13`).
No live unit was touched; both servers were stand-ins on 127.0.0.1.

## The GGUF (no published one; the project's converter)

`nvidia/parakeet-tdt-0.6b-v2` @ `c00e38779b028d48624b08ab3d9909952db43901`
(CC-BY-4.0) has only a `.nemo` on Hugging Face, and the release's model index
does not list it. Converted with NeMo-Speech.cpp's own `convert_model.py` at
tag `v0.1.0` (`4f9676226f66`), `requirements.txt` in a venv outside the tree
(torch 2.6.0+cpu, numpy 1.26.4, sentencepiece 0.2.3):

    python convert_model.py nvidia/parakeet-tdt-0.6b-v2 \
        --revision c00e38779b028d48624b08ab3d9909952db43901 \
        --outfile parakeet-tdt-0.6b-v2.q8_0.gguf     # default q8_0, block layout

`convert.log` holds the output (27 s, 4.2 GB RSS). Result
`e53065aca673ccb72a0c3c31383512efa59e4d7c28a20a813f397aa44ac3a1ec`,
700,133,856 B; checkpoint sha256 `d99e3995...8b28c` (the LFS oid). It is at
`/home/ryan/build/nemo-speech/models/nvidia/parakeet-tdt-0.6b-v2/c00e38779b028d48624b08ab3d9909952db43901/`.

**The route was checked against v3.** The same command run on v3's
checkpoint (@ `541d1f99`) gives a GGUF with the live one's tensor set,
shapes and types (`gguf_diff.py`). 699 of 701 tensors are byte-identical. The
two that differ are rebuilt by the converter rather than read from the checkpoint:
`preprocessor.fb` (equal values) and `encoder.pos_enc.pe` (max |diff|
4.9e-4, fp32 `sin` at large positions on this aarch64 CPU). The converter also
embeds the SentencePiece model (`asr.tokenizer.spm_model`), which the
published file does not. Served side by side on the ring below, that
reconverted v3 wrote the published v3's text on **944 of 1,000** clips. So
about 6 % of the clips change text from the conversion alone, nearly all of
them noisy overheard speech. Part of any v2-against-v3 difference is that,
not the model.

## The deadline and the text, 1,000 clips

The ring is gx10-1's `BRAIN_VOICE_CLIP_DIR`, 1,000 clips, 2026-11-29T08:13Z to
2026-11-30T17:23Z, copied read-only. Each clip is the exact bytes the gateway
sent. Each clip went once to each server through the gateway's own
`second_pass._post`, in alternating order, timed as `transcribe` times it.
The first listen's text comes from brain.log `voice: turn ended` (999 joined,
all 999 length-checked against `streaming_chars`). The stored text comes from
`turns` (856 joined). Command:

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
    PYTHONPATH=brain/src:mind/src:body/src:perception/src \
    uv run python bench/710b/bench_710b.py CLIPS marks.json turns.json \
        turn_ended.log http://127.0.0.1:18914/v1/audio/transcriptions \
        http://127.0.0.1:18915/v1/audio/transcriptions run1.jsonl
    python3 -I bench/710b/summarise.py bench/710b/run1.jsonl

| run | model | inside 250 ms | p50 | p95 | p99 | max | empty | non-Latin |
|---|---|---|---|---|---|---|---|---|
| 1 | v2 | 1000/1000 | 64.4 | 124.4 | 171.4 | 244.6 | 38 | 0 |
| 1 | v3 | 1000/1000 | 66.2 | 129.5 | 185.8 | 211.9 | 46 | 4 |
| 2 | v2 | 1000/1000 | 64.0 | 124.6 | 162.8 | 202.3 | 38 | 0 |
| 2 | v3 | 998/1000 | 65.9 | 128.7 | 183.3 | 306.5 | 46 | 4 |

Times are in ms. The GPU was at 91 % from the other benches on the box. The
live v3's own `second_pass_ms` on the same 997 rows is p50 17.2, p95 72.9 and
max 408.6, with 4 over 250 ms. The two-server figures are slower than live,
but both models ran under the same load. The texts were identical across the
two runs (1000/1000 for each model). Clips run 1.8 s at p50, 5.5 s at p95
and 10.3 s at most.

v2 and v3 agree exactly on 241 of 1,000 clips. Under the gateway's rule
(`strip().lower()` unequal, non-empty, Latin, in time), the answer differs
from the first listen and is taken on 886/999 clips for v2 and 875/999 for v3.
On his 26 `voice` turns the figures are 22 for v2 and 21 for v3. On the 830
`overheard` clips they are 763 for v2 and 775 for v3.

## 710's Cyrillic cases the ring still holds

Of 710's eleven, three are still in the ring. A fourth came after 710's count
window and before its guard went live:

| clip | first listen | v3 (stored) | v2 |
|---|---|---|---|
| 20261130T073608.549Z | `Richie` | `Витя.` | `Reachy.` |
| 20261130T073653.925Z | `Reggie.` | `Причи.` | `Reach here.` |
| 20261130T073705.444Z | `Richie` | `Включи.` | `Richie.` |
| 20261130T075447.537Z | (empty) | `Продолжение следует...` | `But it is.` |

v2 answered in Latin script on all four, and on all 1,000 clips (0 non-Latin).
