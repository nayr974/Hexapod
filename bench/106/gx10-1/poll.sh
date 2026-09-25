#!/bin/bash
# task 106 scratch: bounded read-only /metrics poller. 30 samples, 60 s apart.
out=/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/106/metrics_series.txt
for i in $(seq 1 30); do
  ts=$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)
  body=$(curl -s --max-time 8 http://127.0.0.1:18300/metrics)
  echo "$body" | awk -v ts="$ts" '
    /^vllm:(request_prefill_time_seconds|request_decode_time_seconds|request_inference_time_seconds|request_queue_time_seconds|e2e_request_latency_seconds|time_to_first_token_seconds|request_generation_tokens|request_prompt_tokens)_(count|sum)\{/ {split($1,a,"{"); print ts, a[1], $2}
    /^vllm:(prompt_tokens_total|generation_tokens_total|prompt_tokens_cached_total)\{/ {split($1,a,"{"); print ts, a[1], $2}
    /^vllm:request_success_total\{.*finished_reason="(stop|length|abort)"/ {match($0,/finished_reason="[a-z]+"/); r=substr($0,RSTART+17,RLENGTH-18); print ts, "vllm:success_"r, $2}
    /^vllm:num_requests_(running|waiting)\{/ {split($1,a,"{"); print ts, a[1], $2}
  ' >> "$out"
  sleep 60
done
echo "DONE $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$out"
