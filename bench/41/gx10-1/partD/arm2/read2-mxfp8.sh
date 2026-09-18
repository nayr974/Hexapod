#!/usr/bin/env bash
# D.4 READ 2, taken FIRST, before any timing: does an MXFP8 GEMM run on sm_121?
# A fallback GEMM would make every number after it a measurement of something else.
# Prints evidence only -- the verdict is written by a human against the prediction
# recorded in results 41 BEFORE this boot.
set -uo pipefail
echo "=== device"
nvidia-smi --query-gpu=name,compute_cap --format=csv,noheader
echo "=== kernel / backend selection lines from the engine's own boot log"
docker logs qwen38-flash 2>&1 \
  | sed -e 's/\x1b\[[0-9;]*m//g' \
  | grep -iE "Selected .*Kernel|MoE backend|quant|mxf8|mxfp8|nvfp4|fallback|not supported|unsupported|no kernel|cutlass|sm_1[0-9]+" \
  | awk '{print substr($0,1,200)}' | sort -u
echo "=== any CUDA arch / cubin complaint (these are the fallback's signature)"
docker logs qwen38-flash 2>&1 | sed -e 's/\x1b\[[0-9;]*m//g' \
  | grep -iE "no kernel image|invalid device function|not compiled|arch|capability|PTX" \
  | awk '{print substr($0,1,200)}' | sort -u | head -20
echo "=== errors / tracebacks"
docker logs qwen38-flash 2>&1 | sed -e 's/\x1b\[[0-9;]*m//g' \
  | grep -iE "^.*(ERROR|Traceback|RuntimeError|refusing)" \
  | awk '{print substr($0,1,200)}' | head -20
