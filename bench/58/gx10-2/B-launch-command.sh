#!/bin/bash
docker run \
    -d --name vllm-t58-smoke \
    --gpus all --network host --ipc host \
    --cap-add SYS_NICE --cap-add SYS_PTRACE --ulimit memlock=-1 --ulimit stack=67108864 \
    --memory 100g --memory-swap 100g \
    -e HF_HUB_OFFLINE=1 \
    -e TRANSFORMERS_OFFLINE=1 \
    -e VLLM_PLE_CPU_OFFLOAD=1 \
    -e VLLM_PLE_PACKED_TABLE_DIR=/root/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4 \
    -e VLLM_PLE_OFFLOAD_STEP_TIMEOUT=300 \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/draft_vocab_en_code_47k.txt:/root/draft_vocab.txt:ro \
    -e VLLM_MTP_DRAFT_VOCAB=/root/draft_vocab.txt \
    -e HF_HOME=/root/.cache/huggingface \
     \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/ple_layer_patched.py:/usr/local/lib/python3.12/dist-packages/vllm/models/qwen3_8_flash_next/nvidia/ple_layer.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/modelopt_patched.py:/usr/local/lib/python3.12/dist-packages/vllm/model_executor/layers/quantization/modelopt.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/qsa_ops_patched.py:/usr/local/lib/python3.12/dist-packages/vllm/models/qwen3_8_flash_next/nvidia/ops/qsa.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/qsa_nvidia_patched.py:/usr/local/lib/python3.12/dist-packages/vllm/models/qwen3_8_flash_next/nvidia/qsa.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/mtp_patched.py:/usr/local/lib/python3.12/dist-packages/vllm/models/qwen3_8_flash_next/nvidia/mtp.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/ple_offload/ple_offload_layer.py:/usr/local/lib/python3.12/dist-packages/vllm/model_executor/layers/ple_offload_layer.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/ple_offload/connector.py:/usr/local/lib/python3.12/dist-packages/vllm/v1/ple_offload/connector.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/ple_offload/worker.py:/usr/local/lib/python3.12/dist-packages/vllm/v1/ple_offload/worker.py:ro \
    -v /home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/ple_offload/protocol.py:/usr/local/lib/python3.12/dist-packages/vllm/v1/ple_offload/protocol.py:ro \
    -v /home/ryan/.cache/huggingface:/root/.cache/huggingface \
    -v /home/ryan/.cache/vllm:/root/.cache/vllm \
    -e VLLM_USE_V2_MODEL_RUNNER=1 \
    vllm/vllm-openai:qwen38-flash-next \
    local-inference-lab/Qwen3.8-Flash-Next-NVFP4 \
    --enable-prompt-tokens-details --served-model-name qwen3.8-flash-next --tensor-parallel-size 1 --gpu-memory-utilization 0.786 --max-num-seqs 4 --max-num-batched-tokens 2048 --max-model-len 262144 --kv-cache-dtype fp8 --mamba-ssm-cache-dtype bfloat16 --load-format safetensors --safetensors-load-strategy lazy --enable-chunked-prefill --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --distributed-executor-backend mp --speculative-config '{"method":"mtp","num_speculative_tokens":3,"use_local_argmax_reduction":true}' --compilation-config '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[4,8,12,16]}' \
    --host 127.0.0.1 \
    --port 8899
