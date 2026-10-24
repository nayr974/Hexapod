<!-- Research by the planning session's web agent, 2026-10-24. Every figure below is a vendor card or leaderboard figure, NOT a measurement on our boxes; nothing here is cited as a box number until a results file holds it. -->

# Larger second-pass STT for the speech box: ranked shortlist

Research date: 2026-10-24. Read-only web research plus repo files; nothing installed or run on any box.

**Frame.** The live second pass, parakeet-tdt-0.6b-v3, sits at 6.32 mean WER on the Open ASR Leaderboard (leaderboard paper, arXiv 2510.06961). Most "bigger" models are worse than it: Whisper large-v3 7.44, Parakeet TDT 1.1B 7.02, Parakeet CTC 1.1B 7.40, Voxtral Mini 3B 7.05. Only the LLM-decoder models beat it, by 0.7 to 1.0 points absolute, and two of those also offer keyword biasing, which is the lever that targets names and house words. The slot is a keyed POST to `/v1/audio/transcriptions` with a 250 ms deadline that fails open (`brain/src/brain/gateway_voice/config.py:161`), so any vLLM-served model drops in without gateway code changes. vLLM on GB10 aarch64 CUDA 13 is already proven on this box (Tier B is a vLLM container), but no source reports any of these ASR architectures running on GB10; that step is unverified for every vLLM row.

## Ranked table

| # | Model (params) | Mean WER (Open ASR, source) | AMI WER | arm64 + CUDA 13 runtime today | Memory | OpenAI route | Timestamps / biasing | License |
|---|---|---|---|---|---|---|---|---|
| 1 | IBM Granite Speech 4.1 2B | 5.33 (HF card, Apr 2026) | 8.09 | vLLM, transformers, llama.cpp GGUF; GB10 unverified | weights ~4 GB BF16 (derived from params); runtime unmeasured | yes (vLLM) | no timestamps (the `-plus` variant adds word-level); keyword-list prompt biasing documented | Apache 2.0 |
| 2 | Cohere Transcribe 03-2026 (2B) | 5.42 (HF card) | 8.15 | vLLM 0.19 upstream, transformers 5.4, ggml C++; GB10 unverified | unmeasured | yes (vLLM, documented curl) | neither; no biasing | Apache 2.0 |
| 3 | Qwen3-ASR-1.7B | 5.59 (third-party aggregator, unverified); LS clean 1.63 / other 3.38 (GitHub README) | not published | vLLM (own README); GB10 unverified | unmeasured | yes (vLLM transcription API) | word timestamps via separate ForcedAligner-0.6B; free-text prompt biasing (anecdotal effect only) | Apache 2.0 |
| 4 | NVIDIA Canary-Qwen-2.5B | 5.63 (HF card) | 10.18 | NeMo 2.5 only; no vLLM, no GGUF | weights ~5 GB BF16 (derived); unmeasured | no (would need a wrapper) | none; LLM prompt mode only | CC-BY-4.0 |
| 5 | IBM Granite Speech 3.3 8B | 5.76 (leaderboard paper) | n/a | vLLM | ~16 GB BF16 (derived) | yes | superseded by 4.1 2B | Apache 2.0 |
| 6 | NVIDIA Canary-1B-Flash (883M) | 6.35 (HF card) | 13.11 | NeMo only | unmeasured | no | word timestamps (experimental); no biasing | CC-BY-4.0 |
| 7 | Kyutai stt-2.6b-en | 6.4 (HF card, older leaderboard) | 12.17 | PyTorch/Rust; no vLLM; arm64 unverified | unmeasured | no | 2.5 s built-in delay | CC-BY-4.0 |
| 8 | Voxtral Mini 3B 2507 | 7.05 (HF card) | 16.3 | vLLM; GB10 unverified | ~9.5 GB (HF card) | yes | no timestamps; "system prompts not yet supported" | Apache 2.0 |
| 9 | Parakeet CTC 1.1B | 7.40 (leaderboard paper; HF card 7.4) | 15.62 | **nemo-speech.cpp q8_0 GGUF, same runtime as today** | unmeasured | yes (existing runtime) | unknown | CC-BY-4.0 |
| 10 | Whisper large-v3 / v3-turbo / distil-v3.5 | 7.44 / 7.83 / 7.21 (leaderboard paper) | n/a | vLLM works on DGX Spark (community repo); faster-whisper has **no arm64 CUDA wheel** and CTranslate2 has no CUDA 13 | unmeasured | yes (vLLM) | `verbose_json` timestamps rejected in vLLM 0.7.3, newer unconfirmed; prompt supported | MIT |
| 11 | Parakeet TDT 1.1B | 7.02 (HF card) | 15.90 | NeMo only; not in nemo-speech.cpp | unmeasured | no | none | CC-BY-4.0 |
| 12 | Moonshine (streaming medium) | no mean published; LS clean 2.08 | n/a | transcribe.cpp GGUF | small | no | not a larger model | MIT |

Not viable as "larger": the Nemotron speech family has no English model above 0.6B (Nemotron 3.5 ASR, June 2026, is 0.6B multilingual at 7.91 English). Voxtral Mini 4B Realtime is `/v1/realtime` only, FLEURS English 4.90 at 480 ms delay, not comparable to the table.

## Top three

**Granite Speech 4.1 2B** fits the slot best. It leads the leaderboard, its AMI figure (far-field meeting speech, the closest analogue to a room microphone) is the lowest in the table, and its prompt format takes a keyword list, which is exactly the house-word problem that vocabulary biasing on the streaming model could not reach. It serves through `vllm serve` on the transcription endpoint, so the gateway's existing POST works unchanged. Risks: a Conformer plus LLM decoder is autoregressive, so a 5 to 10 s utterance will cost more than Parakeet's tens of milliseconds and the 250 ms deadline may need raising (unmeasured); it needs a second vLLM process beside Tier B with its own CUDA context and a few GB of unified memory; and nobody has reported this architecture on GB10, so the first step is a stand-in container run. The biasing effect size is a vendor claim ("better keyword list biasing") with no public number.

**Cohere Transcribe 03-2026** is the fast alternative. Over 90 percent of its parameters are in the encoder, it claims three times the throughput of similar-size models, and it is merged upstream in vLLM with a documented curl to the transcription route. It would be the lowest-latency of the LLM-class models. Risks: no timestamps and no biasing of any kind, so it can only win on general accuracy, not on names; requires `--trust-remote-code`; GB10 unverified.

**Qwen3-ASR-1.7B** has the most direct evidence that a prompt fixes a house word: a Home Assistant add-on reports a vocabulary prompt turning "incubator" into "Ecobee", with prompt caching cutting a 3.2 s command from 3.42 s to 2.20 s. It serves on vLLM's transcription API. Risks: the 5.59 mean WER is from a third-party aggregator and unverified; its official English numbers are internal benchmarks; timestamps need a second model; the reported latencies above are seconds, not the sub-second budget here, on unstated hardware.

**Cheapest experiment, no new runtime:** Parakeet CTC 1.1B is a GGUF the existing `nemo-speech` binary loads. But its leaderboard mean (7.40) and AMI (15.62) are worse than the current model's, so it is a control, not a candidate.

## LLM correction as the alternative lever

The published record argues against a context-conditioned rewrite on an already-good transcript. The GenSEC baseline shows LLaMA-13B correction cutting Whisper WER from 11.82 to 8.63, but from a high starting point (arXiv 2409.09785). On child conversations, adding previous utterances as context raised WER versus no-context correction, attributed to error propagation (Interspeech 2025, arXiv 2505.16212). Naderi et al. found correction improved 26 to 30 percent of utterances and worsened 5 to 6 percent, and proposed confidence gating so the LLM only touches uncertain words (arXiv 2407.21414). A correctability study found that when GPT-4 degrades a transcript it tends to hallucinate long spans rather than make small errors (arXiv 2506.16528). The Tier B model is on the box already, so a gated variant is cheap to try, but the evidence says: gate on low-confidence words or N-best disagreement, feed the house-word list, never rewrite freely, and measure against an interleaved control, since the current second pass buys one word in ten utterances and a rewriter can easily lose that.

## URLs used

- https://arxiv.org/html/2510.06961v4
- https://huggingface.co/ibm-granite/granite-speech-4.1-2b
- https://huggingface.co/ibm-granite/granite-speech-4.1-2b-plus
- https://huggingface.co/CohereLabs/cohere-transcribe-03-2026
- https://huggingface.co/blog/CohereLabs/cohere-transcribe-03-2026-release
- https://github.com/QwenLM/Qwen3-ASR
- https://huggingface.co/Qwen/Qwen3-ASR-1.7B
- https://arxiv.org/pdf/2601.21337
- https://benchlm.ai/models/qwen3-asr-1-7b
- https://huggingface.co/nvidia/canary-qwen-2.5b
- https://huggingface.co/nvidia/canary-1b-flash
- https://huggingface.co/nvidia/parakeet-tdt-1.1b
- https://huggingface.co/nvidia/parakeet-ctc-1.1b
- https://github.com/NVIDIA/NeMo-Speech.cpp
- https://github.com/NVIDIA/NeMo-Speech.cpp/releases
- https://huggingface.co/mistralai/Voxtral-Mini-3B-2507
- https://recipes.vllm.ai/mistralai/Voxtral-Mini-4B-Realtime-2602
- https://huggingface.co/kyutai/stt-2.6b-en
- https://github.com/usefulsensors/moonshine
- https://huggingface.co/handy-computer/moonshine-streaming-medium-gguf
- https://docs.vllm.ai/en/latest/models/supported_models.html
- https://github.com/vllm-project/vllm/issues/14818
- https://github.com/itsbnanw/whisper-large-v3-vllm-spark
- https://github.com/OpenNMT/CTranslate2/issues/1933
- https://github.com/speaches-ai/speaches/issues/620
- https://build.nvidia.com/spark/vllm
- https://pasqualepillitteri.it/en/news/5210/nemotron-3-5-asr-nvidia-40-languages-real-time
- https://research.ibm.com/blog/granite-speech-recognition-hugging-face-chart
- https://arxiv.org/pdf/2409.09785
- https://arxiv.org/html/2505.16212
- https://arxiv.org/html/2407.21414v1
- https://arxiv.org/pdf/2506.16528
- https://arxiv.org/pdf/2512.21828

Repo files read: `docs/results/103-stt-quality.md` (both lever sections), `deploy/gx10-2/stt-second-pass.service`, `deploy/gx10-2/stt-nemo-speech.service`, `deploy/gx10-2/models.lock`, `brain/src/brain/gateway_voice/config.py`.
