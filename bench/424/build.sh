#!/usr/bin/env bash
# 424: mainline ggml-org/llama.cpp, CUDA build (no MTP branch). Read-only after this.
set -eu
B=/home/ryan/bench-archive/424
RAW=$B/raw
exec >> "$RAW/build.log" 2>&1
date -u +%FT%TZ
git clone --depth 1 https://github.com/ggml-org/llama.cpp "$B/llama.cpp"
git -C "$B/llama.cpp" log -1 --format='commit %H %cI %s'
export PATH=/usr/local/cuda/bin:$PATH
cmake -S "$B/llama.cpp" -B "$B/llama.cpp/build" -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF
cmake --build "$B/llama.cpp/build" --config Release -j 16 --target llama-server llama-bench llama-cli llama-gguf-split
"$B/llama.cpp/build/bin/llama-server" --version
chmod -R a-w "$B/llama.cpp"
date -u +%FT%TZ; echo BUILD-OK
