BRIEF 839 STEP 0 (gx10-2, 2026-12-06). All Hub reads unauthenticated: token=False, HF_HUB_DISABLE_IMPLICIT_TOKEN=1, HF_TOKEN unset (env -u).
Scripts (scratch, python -I from their own dir; fetched files in remote_* dirs, never imported): 783's ls/commits/blobs/fetch/verify
plus tikcmp.py, cfgdiff.py, fp8sum.py; interpreter /home/ryan/venvs/bench89/bin/python (huggingface_hub 1.32.0).

Checkpoint: Qwen/Qwen4-35B-A3B-FP8 @ 4d35041fcd017a5608bd83bb65388757919d029c (HEAD, 2026-12-04 04:11:19Z, 11 commits: commits.txt).
  snapshot /home/ryan/.cache/huggingface/hub/models--Qwen--Qwen4-35B-A3B-FP8/snapshots/4d35041fcd017a5608bd83bb65388757919d029c
  55 files, 60,201,793,333 B, 0 sha256/blob mismatches (verify.py against the Hub listing: sha256_files_fp8.txt)
  download 2026-12-06T05:38:10Z -> 05:44:17Z (364.8 s), rc 0; MemAvailable low 44,381,696 kB; df avail 195.8 GB -> 136.0 GB.

Remote code against the official base Qwen/Qwen4-35B-A3B @849378c (the reference 783 used), each fetched alone:
  tokenization_qwen4.py, encoding_qwen4.py, processing_qwen4.py, qwen4_detector.py, tokenizer_config.json,
  tokenizer-compat/{chat_template.jinja, tokenizer_config.json, tokenizer.json, vocab.json, merges.txt}: sha256-EQUAL
  (fp8_vs_official_sha256.txt; the downloaded snapshot's copies too: snapshot_vs_official.txt). These are byte-identical to the
  files 783 read in primitive-ai @5e97d19 (same sha256), so 783's read stands: imports only tiktoken/tokenizers/transformers/
  os/shutil (tokenizer), copy/json/re (encoder), transformers (processor), sglang (detector; vLLM does not load it); no socket,
  urllib, requests, subprocess, eval/exec, pickle or environ use (grep re-run here). The tokenizer reads tiktoken.model by local path.
  tiktoken.model DIFFERS by sha256 (FP8 8dde380a..., 4,579,414 B; base 0962a705..., 4,827,458 B) but is the same 248,044-line
  vocabulary: the base file has CRLF line ends, FP8's LF; after CRLF->LF the two are byte-equal (tiktoken_cmp.txt). Unchanged in
  every FP8 revision (fp8_blobs_by_rev.txt).
  config.json differs only by quantization_config (config_diff.txt).

Quantisation (fp8_config_summary.txt): quant_method fp8, weight_block_size [128,128], activation_scheme dynamic (W8A8 FP8,
  block-scaled weights, weight_scale_inv tensors). FP8: the 256 routed experts' gate/up/down in all 40 layers, and the n-gram
  (PLE) table (modules_to_convert), in-shard (no separate ple-* files). BF16 (809 modules_to_not_convert): shared expert, router
  gate, attention q/k/v/o, Gated DeltaNet projections, indexer, hyper-connections, visual, MTP layer, embed_tokens, lm_head.
  Same quantised set as the NVFP4 build (routed experts only); there W4A4 FP4 group-16, here W8A8 FP8 block-128.
  text_config: mamba_ssm_dtype float32, 1 MTP layer (num_hidden_layers 1), ngram_size 3, ple_layer_ids [2].

vLLM: the 783 image, vllm/vllm-openai@sha256:d835af2c... (vLLM 0.1.dev26393+gf247de72b), read by docker create/cp/rm only
  (never run in phase 1). Its qwen4_exp code takes this checkpoint by read: common/ngram_embedding.py maps an Fp8Config
  to Qwen4ExpPLEFp8EmbeddingMethod for the table, and the disk_offload embedding keeps rows in whichever safetensors
  file holds them; the routed experts go through vLLM's Fp8 MoE oracle (backend picked at boot: a start-line read).
  So no newer vLLM is needed by read; that the FP8 MoE kernel initialises on GB10 (sm_121) is a boot read.
