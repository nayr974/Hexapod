#!/bin/bash
# 860: a bench copy of a vLLM engine (Tier B on gx10-2, Tier A on gx10-1), the
# unit's / live container's own image, model, revision, flags, mounts and
# switches, on --network none, with the LIVE ENGINE STOPPED FIRST (a copy
# beside it does not fit the memory floor: 844). The container is root; host
# strace (6.8, same Ubuntu 24.04 glibc as both images) runs INSIDE it as the
# entrypoint (`--seccomp-bpf`: only the traced calls stop), so the user
# namespace question does not arise. Beside it, 844's counter: the copy's own
# netns `Ip: OutNoRoutes` and `Udp: OutDatagrams`, every 15 s, from the host.
# Load: one chat completion every 10 s from a second container on the copy's
# netns (the image's own python3, urllib), not straced.
# Usage: run_vllm_copy.sh tierb|tiera [serve-seconds]   env: BENCH_OUT
set -u
ARM=$1; SECS=${2:-900}
OUT=${BENCH_OUT:?}/$ARM
mkdir -p "$OUT"
NAME=hexapod-860-$ARM
TRACE=(-f --seccomp-bpf -tt -yy -s 200 -o /out/strace.log
       -e trace=connect,sendto,sendmsg,sendmmsg,socket,bind,execve,openat,open)
case $ARM in
tierb)  # deploy/gx10-2/tier-b-qwen36-a3b.service, its ExecStart; key -> bench key
  IMG=vllm/vllm-openai:qwen38-flash-next; PORT=8004; MODEL=tier-b
  RUN=(--gpus all --ipc host --cap-add SYS_NICE --cap-add SYS_PTRACE
       --ulimit memlock=-1 --ulimit stack=67108864 --memory 60g --memory-swap 60g
       -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 -e DO_NOT_TRACK=1
       -e VLLM_API_KEY=bench860 -e HF_HOME=/root/.cache/huggingface
       -v /home/ryan/.cache/huggingface:/root/.cache/huggingface
       -v /home/ryan/.cache/vllm:/root/.cache/vllm)
  ARGS=(unsloth/Qwen3.6-35B-A3B-NVFP4 --host 127.0.0.1 --port 8004 --served-model-name tier-b
       --revision 739af1e7aac320af1682ed1e0cce369af4c5265d --tensor-parallel-size 1
       --enable-prompt-tokens-details --gpu-memory-utilization 0.35 --max-model-len 16384
       --max-num-seqs 4 --max-num-batched-tokens 2048 --enable-chunked-prefill
       --scheduling-policy priority --kv-cache-dtype fp8 --mamba-ssm-cache-dtype bfloat16
       --limit-mm-per-prompt '{"image":1,"video":0}' --skip-mm-profiling
       --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder) ;;
tiera)  # gx10-1 qwen38-flash, read 2026-12-06 by docker inspect one field per read
  IMG=sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a; PORT=18300
  MODEL=qwen3.8-flash-next
  R=/home/ryan/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0-d8/files
  D=/usr/local/lib/python3.12/dist-packages/vllm
  RUN=(--gpus all --ipc host --shm-size 67108864 --cap-add SYS_NICE --cap-add SYS_PTRACE
       --ulimit memlock=-1 --ulimit stack=67108864 --memory 103079215104 --memory-swap 103079215104
       -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 -e DO_NOT_TRACK=1
       -e VLLM_API_KEY=bench860
       -v $R/draft_vocab_en_code_47k.txt:/root/draft_vocab.txt:ro
       -v $R/modelopt_patched.py:$D/model_executor/layers/quantization/modelopt.py:ro
       -v $R/qsa_nvidia_patched.py:$D/models/qwen3_8_flash_next/nvidia/qsa.py:ro
       -v $R/ple_offload/ple_offload_layer.py:$D/model_executor/layers/ple_offload_layer.py:ro
       -v $R/ple_offload/connector.py:$D/v1/ple_offload/connector.py:ro
       -v $R/ple_offload/protocol.py:$D/v1/ple_offload/protocol.py:ro
       -v $R/ple_layer_patched.py:$D/models/qwen3_8_flash_next/nvidia/ple_layer.py:ro
       -v $R/qsa_ops_patched.py:$D/models/qwen3_8_flash_next/nvidia/ops/qsa.py:ro
       -v $R/mtp_patched.py:$D/models/qwen3_8_flash_next/nvidia/mtp.py:ro
       -v $R/ple_offload/worker.py:$D/v1/ple_offload/worker.py:ro
       -v /home/ryan/.cache/huggingface:/root/.cache/huggingface
       -v /home/ryan/.cache/vllm:/root/.cache/vllm)
  ARGS=(/root/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram
       --enable-prompt-tokens-details --served-model-name qwen3.8-flash-next --tensor-parallel-size 1
       --gpu-memory-utilization 0.700 --max-num-seqs 4 --max-num-batched-tokens 2048
       --max-model-len 262144 --kv-cache-dtype fp8 --mamba-ssm-cache-dtype bfloat16
       --load-format safetensors --safetensors-load-strategy lazy --enable-chunked-prefill
       --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder
       --distributed-executor-backend mp
       --compilation-config '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[1,2,3,4]}'
       --scheduling-policy priority --enable-log-requests --mm-processor-cache-gb 0
       --host 127.0.0.1 --port 18300) ;;
*) echo "arm tierb|tiera" >&2; exit 2 ;;
esac
docker run -d --rm --restart no --name "$NAME" --network none --hostname hexapod-860-bench \
  "${RUN[@]}" -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/out" \
  --entrypoint /usr/bin/strace "$IMG" "${TRACE[@]}" vllm serve "${ARGS[@]}" || exit 1
date -u +"%TZ started $NAME" | tee "$OUT/watch.log"
onr() { P=$(docker inspect "$NAME" --format '{{.State.Pid}}' 2>/dev/null) || return
  awk '/^Ip:/{if(!h){split($0,k);h=1}else{split($0,v);for(i in k)if(k[i]=="OutNoRoutes")o=v[i]}}
       /^Udp:/{if(!u){split($0,q);u=1}else{split($0,w);for(i in q)if(q[i]=="OutDatagrams")d=w[i]}}
       END{printf "OutNoRoutes %s UdpOut %s", o, d}' /proc/$P/net/snmp; }
served=""; loadpid=""
for i in $(seq 1 400); do
  echo "$(date -u +%TZ) $(onr) MemAvailable $(awk '/MemAvailable/{print $2}' /proc/meminfo)" >> "$OUT/watch.log"
  if [ -z "$served" ] && docker logs "$NAME" 2>&1 | grep -q 'Application startup complete'; then
    served=$(date -u +%s); echo "SERVED $(date -u +%TZ)" >> "$OUT/watch.log"
    docker run -d --rm --name "$NAME-load" --network "container:$NAME" --entrypoint python3 "$IMG" -c "
import json,time,urllib.request
t0=time.time();ok=err=0
while time.time()-t0<$SECS:
    try:
        r=urllib.request.Request('http://127.0.0.1:$PORT/v1/chat/completions',data=json.dumps({'model':'$MODEL','max_tokens':32,'messages':[{'role':'user','content':'Name one colour.'}]}).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer bench860'})
        urllib.request.urlopen(r,timeout=120).read();ok+=1
    except Exception as e:
        err+=1;print('error',e,flush=True)
    time.sleep(10)
print('ok',ok,'errors',err,flush=True)
time.sleep(3600)" >/dev/null
  fi
  [ -n "$served" ] && [ $(( $(date -u +%s) - served )) -ge "$SECS" ] && break
  docker inspect "$NAME" >/dev/null 2>&1 || { echo "BENCH GONE" >> "$OUT/watch.log"; break; }
  sleep 15
done
docker logs "$NAME-load" > "$OUT/load.log" 2>&1; docker stop -t 5 "$NAME-load" >/dev/null 2>&1
d=$(mktemp -d); docker cp "$NAME:/root/.config/vllm/usage_stats.json" "$d/u.json" 2>/dev/null \
  && echo "usage file rows $(wc -l < "$d/u.json")" >> "$OUT/watch.log" || echo "usage file ABSENT" >> "$OUT/watch.log"; rm -rf "$d"
docker logs "$NAME" > "$OUT/server.log" 2>&1
docker stop -t 30 "$NAME" >/dev/null
date -u +"%TZ stopped $NAME" >> "$OUT/watch.log"
