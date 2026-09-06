# Note for the reviewer: the embedding model, for `deploy/models.md`

Task 11 Part C added one model to this box. The brief says the worker does not
edit `deploy/models.md` or `deploy/models.lock`; this file is everything the
planning session needs to add the row, in the shape the manifest's table uses.

## What it is, and what it is not

| field | value |
|---|---|
| what serves it | **nothing.** No unit, no port, no container. It is loaded **in the brain process** by `brain.gateway.embed.BgeSmallEmbedder` and reached through `ModelGateway.embed`. |
| repo | `BAAI/bge-small-en-v1.5` |
| revision (pinned) | `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` (repo head, 2024-02-22) |
| runtime | **onnxruntime 1.29.0**, `CPUExecutionProvider`, 2 intra-op / 1 inter-op thread. Already a `brain` dependency (`brain/pyproject.toml`). No torch, no sentence-transformers, no optimum, no ONNX export step: the repo ships its own `onnx/model.onnx`. |
| tokenizer | `tokenizers` **0.23.2**, added by this task (`uv add --package brain "tokenizers>=0.22"`; the aarch64 wheel exists, no Rust build). It pulled `huggingface-hub`, `hf-xet`, `filelock`, `fsspec`, `tqdm` as transitive deps — none is imported by the brain. |
| on disk | `~/.cache/huggingface/hub/models--BAAI--bge-small-en-v1.5/` — **128 MiB / 133,806,692 B**, the standard HF cache layout every other model here uses (blobs + a snapshot of symlinks + `refs/main`). |
| licence | **MIT** (the repo's `license:mit` tag). |
| load time | **171–187 ms**, measured (`bench/11/partC/recall-timing.txt`). Once, at brain start. |
| per-call cost | **~6 ms p50 / ~8 ms p95** for one spoken-length query, same record. |

## The size the brief expected

The brief estimated "~30 MB". **It is 133 MB.** 30 MB is bge-small's *int8
quantised* ONNX, which the official BAAI repo does not carry — only community
mirrors do (`Xenova/bge-small-en-v1.5`'s `model_quantized.onnx`). The fp32
file from the model's own repo was chosen instead, deliberately:

* it is the model the card and the MTEB numbers describe, with no quantiser
  between the published weights and what this box runs;
* the mirror would have added a second publisher to trust for a 100 MB saving
  on a machine with 121 GiB of unified memory and 128 MB of model;
* it costs ~6 ms per call, which is 1.5 % of recall's 0.4 s budget. An int8
  build would save perhaps 3 ms of a budget with 340 ms of headroom at 50,000
  rows. There is nothing to buy.

If the quantised build is ever wanted, `brain.gateway.embed.BgeSmallEmbedder`
takes a `model_dir=`; nothing else changes.

## Files and hashes

Computed on 2026-09-06 over the files in the snapshot, `sha256sum`. The big one
matches the LFS oid the HF API reports for that revision, so the download is
verified against the hub's own record and not only against itself.

```
sha256                                                            bytes      path
094f8e891b932f2000c92cfc663bac4c62069f5d8af5b5278c4306aef3084750       743  config.json
d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66    711396  tokenizer.json
9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3       366  tokenizer_config.json
b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3       125  special_tokens_map.json
d1caf60c96f5fba2157c0c26b76d80818fad6cf0b8eb5e73ec372ff9818eba5c       190  1_Pooling/config.json
828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35 133093490  onnx/model.onnx
```

Snapshot root:
`/home/ryan/.cache/huggingface/hub/models--BAAI--bge-small-en-v1.5/snapshots/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`

`pytorch_model.bin`, `model.safetensors`, `vocab.txt`, `README.md`,
`modules.json`, `sentence_bert_config.json` and
`config_sentence_transformers.json` were **not** downloaded: nothing here loads
torch weights, and `tokenizer.json` is self-contained. That is why the on-disk
size is 128 MiB and not the 380 MiB a full clone would be.

## How it got here, and how to get it again

`bench/11/partC/fetch_bge_small.py` — stdlib `urllib` into the HF cache layout,
no `huggingface_hub` call, blobs named the way HF names them (sha256 oid for
the LFS file, git blob sha1 for the rest) so `deploy/gen-models-lock.py` sees a
normal snapshot. Re-running it is a no-op when the files are already there.

    uv run python bench/11/partC/fetch_bge_small.py

## Pooling and normalisation, since the manifest row should say

CLS pooling then L2 normalise. `1_Pooling/config.json` in this revision:
`pooling_mode_cls_token: true`, every other mode false. The unit length matters
to the store: `embeddings` declares `distance_metric=cosine`, and
`brain.context.recall` reads the returned distance as `1 - cosine similarity`
so the rules doc's `min_score 0.35` compares directly. Queries get bge's own
retrieval instruction prefix ("Represent this sentence for searching relevant
passages: "); stored text does not.

## Suggested manifest row wording

> **6. Embeddings (recall)** — no unit; loaded in-process by the brain
> (`brain.gateway.embed`), reached through `ModelGateway.embed`, ledger `tier`
> = `embed`. `BAAI/bge-small-en-v1.5` @ `5c38ec7c…`, `onnx/model.onnx`
> 133,093,490 B sha256 `828e1496…` (+ `tokenizer.json` 711,396 B sha256
> `d241a60d…`), 128 MiB on disk in the HF cache, MIT. onnxruntime 1.29.0 on
> **CPU** — no GPU memory, no port. Loads in ~187 ms; ~6 ms p50 per query.
> Source: `bench/11/partC/recall-timing.txt`, `bench/11/partC/MODELS-NOTE.md`.
