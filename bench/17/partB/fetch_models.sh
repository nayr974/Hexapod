#!/usr/bin/env bash
# Task 17 B.2: download the HF-cache models deploy/models.lock requires.
# Revisions are the ones models.lock pins; nothing here resolves "main".
#
# INTERFACE NOTE (planning-session ruling): gx10-2 had NO wired LAN when these
# ran -- enP7s7 has had no carrier since the 2026-09-06 23:30 boot -- so every
# time below is over Wi-Fi wlP9s9 (10.0.0.46, SSID Trogdor5G). Do not read these
# as this box's wired numbers.
set -u
HF=/home/ryan/venvs/vllm/bin/hf
export HF_HOME=/home/ryan/.cache/huggingface

# repo <TAB> revision <TAB> label
while IFS=$'\t' read -r repo rev label; do
  [ -z "${repo:-}" ] && continue
  echo ""
  echo "===== $label : $repo @ $rev ====="
  before=$(df --output=used -B1 / | tail -1)
  t0=$(date +%s.%N); echo "start: $(date -Is)"
  $HF download "$repo" --revision "$rev" > /dev/null 2>/tmp/hf_err.txt || { echo "FAILED"; tail -3 /tmp/hf_err.txt; continue; }
  t1=$(date +%s.%N); echo "end:   $(date -Is)"
  after=$(df --output=used -B1 / | tail -1)
  awk -v t0="$t0" -v t1="$t1" -v b="$before" -v a="$after" 'BEGIN {
    d=t1-t0; bytes=a-b;
    printf "wall: %.1f s   disk delta: %d B (%.2f GiB)   rate: %.1f MB/s\n", d, bytes, bytes/1073741824, (bytes/1000000)/d
  }'
done <<'REPOS'
unsloth/Qwen3.8-27B-NVFP4	57926baca9a82b4d6906b43f2750d55315f5b10f	tier-a
Qwen/Qwen3.5-4B	851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a	tier-b
Qwen/Qwen3-TTS-12Hz-1.7B-Base	fd4b254389122332181a7c3db7f27e918eec64e3	tts-base
Qwen/Qwen3-TTS-Tokenizer-12Hz	7dd38ad4e9bad454aae9cd937d0cd577604fe229	tts-tokenizer
BAAI/bge-small-en-v1.5	5c38ec7c405ec4b44b94cc5a9bb96e735b38267a	embed-bge-small
REPOS
echo ""
echo "===== disk after ====="; df -h / | tail -1
