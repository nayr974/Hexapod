#!/bin/bash
# BRIEF 883: fetch Cohere Transcribe 2.0's pinned weights and the transformers
# overlay 881 measured, ONCE, apart from any run, into the paths
# stt-second-pass-cohere.service mounts. No token (the repo is not gated) and
# nothing on a command line but public URLs. Re-running verifies and skips.
set -eu
REV=48365bd792a8542f8a833ee468c261106a9dc80d
TF=4d3c8dcf9064055d92f5ff36b6b5e25706cb79c0
SHA=fa297096a0ca09110b7d21c89a8987ed5e8bfbd377809221dd45f0da11319e30
BASE=/home/ryan/build/cohere-transcribe-2.0
W=$BASE/$REV
O=$BASE/overlay-tf-4d3c8dcf
mkdir -p "$W/alignment_tokenizer" "$BASE/src"
R=https://huggingface.co/CohereLabs/cohere-transcribe-2.0/resolve/$REV
for f in config.json generation_config.json processor_config.json chat_template.jinja \
         special_tokens_map.json tokenizer.json tokenizer_config.json fp8_scales.safetensors \
         alignment_tokenizer/tokenizer.json alignment_tokenizer/tokenizer_config.json; do
  [ -s "$W/$f" ] || curl -sfL -o "$W/$f" "$R/$f"
done
[ -s "$W/model.safetensors" ] || curl -sfL -o "$W/model.safetensors" "$R/model.safetensors"
echo "$SHA  $W/model.safetensors" | sha256sum -c -
if [ ! -d "$O/transformers" ]; then
  curl -sfL -o "$BASE/src/transformers-$TF.tar.gz" "https://codeload.github.com/huggingface/transformers/tar.gz/$TF"
  tar -C "$BASE/src" -xzf "$BASE/src/transformers-$TF.tar.gz"
  uv pip install --quiet --target "$O" --python-version 3.12 --python-platform aarch64-manylinux_2_28 \
    --no-deps "$BASE/src/transformers-$TF" huggingface-hub==2.6.0 tokenizers==0.23.3
  uv pip install --quiet --target "$O" --python-version 3.12 --python-platform aarch64-manylinux_2_28 \
    'httpx2>=2.0.0,<3' 'hf-xet>=1.8.0,<2' 'click>=8.4.2,<9'
fi
echo "cohere-transcribe-2.0 @$REV and overlay tf $TF in $BASE"
