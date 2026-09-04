# Task 02, Part G steps 2-4: the NGC container cross-check on gx10-1

Step 1 (does a container see the GPU at all) is `bench/02/docker/gpu-check.txt`
and is not repeated here. Its answer, in one line: **yes, natively** — Docker
29.2.1 reads `/var/run/cdi/nvidia.yaml` on its own, `--device nvidia.com/gpu=all`
and `--gpus all` both give a working `nvidia-smi` inside, no `daemon.json`, no
`nvidia-ctk runtime configure`, no sudo.

This file is the raw record for steps 2, 3 and 4: stop the native servers, pull
`nvcr.io/nvidia/vllm:26.08-py3`, serve Tier A's **step 7** configuration (MTP
n=3 — the task 01 final config, chosen so the row compares with the native
`mtp3`/`mtp3b` rows and not with the step 8 DFlash2 one), run the frozen battery
against it, then put the native servers back.

Prose, the comparison table and the conclusion: `docs/results/02-tier-b-and-floor-deadline.md`, Part G.

`$SCRATCH` in the transcripts below is a per-session temporary directory
outside the repo, used only for intermediate JSON and helper scripts; no
recorded result depends on its path.

## Box and versions

| | |
|---|---|
| host | gx10-1, DGX OS / Ubuntu 24.04 arm64, kernel `6.17.0-1032-nvidia` |
| GPU | NVIDIA GB10, sm_121, driver `580.173.02`, CUDA 13.0 |
| docker | server 29.2.1, containerd 2.2.1, runc 1.3.4, default runtime `runc` |
| nvidia-container-toolkit | 1.20.0 |
| native vLLM | 0.28.0 in `/home/ryan/venvs/vllm` (python 3.12.14), torch 2.13.0+cu130 |
| Tier A model | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f` |
| battery | `bench-matrix.sh`, `hasso5703/dgx-spark-qwen38` @ `47d382973ad76e826afe4eb9741100fa0968f5e2` |

Every `docker` command below is wrapped in `sg docker -c "..."`: this shell was
started before `usermod -aG docker ryan`, so its own credentials do not carry the
group.

---

# Step 2: stop the native servers, pull the image, serve Tier A step 7 in it

```
## 2a: state before anything is stopped
$ date -Is; echo; echo "--- the two native servers ---"; ps -o pid=,lstart=,etime=,args= -p 1127408 -p 605850 | cut -c1-200; echo; echo "--- health ---"; for p in 8000 8004; do echo -n "  :$p /health -> "; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:$p/health; done; echo; echo "--- ports ---"; ss -ltnp 2>/dev/null | grep -E "127.0.0.1:(8000|8004)"; echo; echo "--- free -h ---"; free -h; echo; echo "--- uptime ---"; uptime; echo; echo "--- nvidia-smi ---"; nvidia-smi --query-gpu=power.draw,temperature.gpu,clocks.sm,utilization.gpu --format=csv,noheader
started: 2026-09-04T21:31:25+00:00
------------------------------------------------------------------------------
2026-09-04T21:31:25+00:00

--- the two native servers ---
 605850 Fri Sep  4 17:16:42 2026    04:14:43 /home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8004 --served-model-name tier-b --revision 85
1127408 Fri Sep  4 21:14:29 2026       16:55 /home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 --served-model-name tier-a --r

--- health ---
  :8000 /health -> 200
  :8004 /health -> 200

--- ports ---
LISTEN 0      2048                                  127.0.0.1:8004       0.0.0.0:*    users:(("vllm",pid=605850,fd=43))            
LISTEN 0      2048                                  127.0.0.1:8000       0.0.0.0:*    users:(("vllm",pid=1127408,fd=43))           

--- free -h ---
               total        used        free      shared  buff/cache   available
Mem:           121Gi        92Gi       1.3Gi       699Mi        29Gi        28Gi
Swap:           15Gi       6.8Gi       9.2Gi

--- uptime ---
 21:31:25 up 16:00,  3 users,  load average: 3.86, 4.20, 4.67

--- nvidia-smi ---
12.69 W, 48, 2411 MHz, 3 %
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.143 s
finished: 2026-09-04T21:31:25+00:00
```

```
## 2b: stop both native servers (kill by PID; never pkill on the shared venv path)
$ 
set -u
for P in 1127408 605850; do
  echo "[$(date -Is)] kill $P"
  kill "$P"
done
for P in 1127408 605850; do
  for i in $(seq 1 180); do kill -0 "$P" 2>/dev/null || break; sleep 1; done
  if kill -0 "$P" 2>/dev/null; then echo "[$(date -Is)] pid $P STILL ALIVE after 180 s"; else echo "[$(date -Is)] pid $P exited"; fi
done
for PORT in 8000 8004; do
  for i in $(seq 1 60); do ss -ltn | grep -q "127.0.0.1:$PORT" || break; sleep 1; done
  if ss -ltn | grep -q "127.0.0.1:$PORT"; then echo "[$(date -Is)] port $PORT STILL BOUND"; else echo "[$(date -Is)] port $PORT free"; fi
done
echo
echo "--- any vllm process left? ---"
ps -eo pid=,args= | grep -c "[v]llm serve" || true
ps -eo pid=,args= | grep "[v]llm serve" | cut -c1-120 || echo "  (none)"
echo
echo "--- free -h after both servers are down ---"
free -h
echo
echo "--- nvidia-smi ---"
nvidia-smi --query-gpu=power.draw,temperature.gpu,clocks.sm,utilization.gpu --format=csv,noheader
echo
echo "--- uptime ---"
uptime
started: 2026-09-04T21:31:37+00:00
------------------------------------------------------------------------------
[2026-09-04T21:31:37+00:00] kill 1127408
[2026-09-04T21:31:37+00:00] kill 605850
[2026-09-04T21:31:45+00:00] pid 1127408 exited
[2026-09-04T21:31:45+00:00] pid 605850 exited
[2026-09-04T21:31:45+00:00] port 8000 free
[2026-09-04T21:31:45+00:00] port 8004 free

--- any vllm process left? ---
0

--- free -h after both servers are down ---
               total        used        free      shared  buff/cache   available
Mem:           121Gi       7.6Gi        85Gi       528Mi        30Gi       113Gi
Swap:           15Gi       1.6Gi        14Gi

--- nvidia-smi ---
11.93 W, 49, 2411 MHz, 0 %

--- uptime ---
 21:31:45 up 16:00,  3 users,  load average: 4.88, 4.44, 4.74
------------------------------------------------------------------------------
exit status: 0
elapsed: 8.105 s
finished: 2026-09-04T21:31:45+00:00
```

## 2c: pull `nvcr.io/nvidia/vllm:26.08-py3`

Deviation from the brief's ordering, recorded because it changes nothing but the
clock: the pull was **started at 21:28:49Z, while both native servers were still
up**, and finished at 21:33:21Z, i.e. it overlapped step 2b's shutdown (21:31:37Z).
The pull is network + disk only — its peak RSS was 26 MB and it wrote nothing to
GPU memory — so it cannot perturb a measurement, and doing it concurrently saved
about 4.5 minutes of downtime. No measurement was taken while it ran.

Full transcript with `/usr/bin/time -v`: `bench/02/docker/pull.txt`.

```
## 2c: pull result (from bench/02/docker/pull.txt) + digest, arch and size on disk
$ 
echo "--- head of the pull transcript ---"
head -3 /home/ryan/Repos/Hexapod/bench/02/docker/pull.txt
echo "..."
grep -E "^(Digest|Status):" /home/ryan/Repos/Hexapod/bench/02/docker/pull.txt
grep -E "Elapsed \(wall clock\)|Maximum resident" /home/ryan/Repos/Hexapod/bench/02/docker/pull.txt
grep "^finished:" /home/ryan/Repos/Hexapod/bench/02/docker/pull.txt
echo
echo "--- layers pulled ---"
grep -c "Pull complete" /home/ryan/Repos/Hexapod/bench/02/docker/pull.txt
echo
echo "--- docker images --digests ---"
sg docker -c "docker images nvcr.io/nvidia/vllm --digests"
echo
echo "--- docker image inspect ---"
sg docker -c "docker image inspect nvcr.io/nvidia/vllm:26.08-py3 --format 'Id: {{.Id}}{{println}}RepoDigests: {{.RepoDigests}}{{println}}Arch: {{.Architecture}}/{{.Os}}{{println}}Created: {{.Created}}{{println}}Size (uncompressed on disk): {{.Size}} bytes{{println}}Entrypoint: {{.Config.Entrypoint}}{{println}}Cmd: {{.Config.Cmd}}{{println}}WorkingDir: {{.Config.WorkingDir}}{{println}}User: [{{.Config.User}}]'"
echo
echo "--- docker system df ---"
sg docker -c "docker system df"
echo
echo "--- df -h / ---"
df -h /
started: 2026-09-04T21:33:39+00:00
------------------------------------------------------------------------------
--- head of the pull transcript ---
=== docker pull nvcr.io/nvidia/vllm:26.08-py3 ===
started: 2026-09-04T21:28:49+00:00
26.08-py3: Pulling from nvidia/vllm
...
Digest: sha256:4b16878dc624fc3dcef3d9cf13564c148b602698219c846f275012d49cdb3b56
Status: Downloaded newer image for nvcr.io/nvidia/vllm:26.08-py3
	Elapsed (wall clock) time (h:mm:ss or m:ss): 4:32.30
	Maximum resident set size (kbytes): 26660
finished: 2026-09-04T21:33:21+00:00

--- layers pulled ---
34

--- docker images --digests ---
REPOSITORY            TAG         DIGEST                                                                    IMAGE ID       CREATED       SIZE
nvcr.io/nvidia/vllm   26.08-py3   sha256:4b16878dc624fc3dcef3d9cf13564c148b602698219c846f275012d49cdb3b56   20b5b6d2f470   11 days ago   25.5GB

--- docker image inspect ---

template parsing error: template: :1:250: executing "" at <.Config.Cmd>: map has no entry for key "Cmd"

--- docker system df ---
TYPE            TOTAL     ACTIVE    SIZE      RECLAIMABLE
Images          2         0         25.95GB   0B (0%)
Containers      0         0         0B        0B
Local Volumes   0         0         0B        0B
Build Cache     0         0         0B        0B

--- df -h / ---
Filesystem      Size  Used Avail Use% Mounted on
/dev/nvme0n1p2  916G  126G  744G  15% /
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.061 s
finished: 2026-09-04T21:33:39+00:00
```

```
## 2d: image config (arm64 confirmed: image id == the arm64 config digest recorded in gpu-check.txt step 6b)
$ 
sg docker -c "docker image inspect nvcr.io/nvidia/vllm:26.08-py3" > $SCRATCH/vllmimg.json
python3 -c "
import json
d=json.load(open(\"$SCRATCH/vllmimg.json\"))[0]
c=d[\"Config\"]
print(\"Id                 :\", d[\"Id\"])
print(\"RepoDigests        :\", d[\"RepoDigests\"])
print(\"Arch/Os            :\", d[\"Architecture\"]+\"/\"+d[\"Os\"])
print(\"Created            :\", d[\"Created\"])
print(\"Size on disk       :\", d[\"Size\"], \"bytes =\", round(d[\"Size\"]/2**30,2), \"GiB\")
print(\"Layers             :\", len(d[\"RootFS\"][\"Layers\"]))
print(\"Entrypoint         :\", c.get(\"Entrypoint\"))
print(\"Cmd                :\", c.get(\"Cmd\"))
print(\"User               :\", repr(c.get(\"User\",\"\")))
print(\"WorkingDir         :\", c.get(\"WorkingDir\"))
print()
print(\"-- env of interest --\")
for e in c.get(\"Env\",[]):
    k=e.split(\"=\")[0]
    if any(t in k for t in (\"CUDA\",\"NVIDIA\",\"VLLM\",\"PYTHON\",\"PATH\",\"LD_LIB\",\"HF\",\"TORCH\",\"OMPI\",\"NCCL\")):
        print(\"  \", e[:220])
"
started: 2026-09-04T21:33:56+00:00
------------------------------------------------------------------------------
Id                 : sha256:20b5b6d2f4709f6a72aa954b87bf46f806462314c81df095f9d20252683158b4
RepoDigests        : ['nvcr.io/nvidia/vllm@sha256:4b16878dc624fc3dcef3d9cf13564c148b602698219c846f275012d49cdb3b56']
Arch/Os            : arm64/linux
Created            : 2026-08-24T10:01:09.804645399Z
Size on disk       : 25538756362 bytes = 23.78 GiB
Layers             : 43
Entrypoint         : ['/opt/nvidia/nvidia_entrypoint.sh']
Cmd                : None
User               : ''
WorkingDir         : /workspace

-- env of interest --
   PATH=/opt/ffmpeg-safe/bin:/usr/local/lib/python3.12/dist-packages/torch_tensorrt/bin:/usr/local/cuda/bin:/usr/local/nixlbench/bin:/usr/local/nixl/bin:/usr/local/nvidia/bin:/usr/local/cuda/bin:/usr/local/mpi/bin:/usr/loca
   NCCL_NET_PLUGIN=spcx
   OMPI_MCA_coll_hcoll_enable=0
   CUDA_VERSION=13.4.1.012
   CUDA_DRIVER_VERSION=615.65.02
   _CUDA_COMPAT_PATH=/usr/local/cuda/compat
   NVIDIA_REQUIRE_CUDA=cuda>=9.0
   NCCL_VERSION=2.30.7+cuda13.3
   NVPTXCOMPILER_VERSION=13.4.59
   CUDA_ARCH_LIST=8.0 8.6 9.0 10.0 11.0 12.0
   CUTILE_PYTHON_VERSION=1.5.0
   LD_LIBRARY_PATH=/opt/ffmpeg-safe/lib:/usr/local/lib/python3.12/dist-packages/torch/lib:/usr/local/lib/python3.12/dist-packages/torch_tensorrt/lib:/usr/local/nixlbench/lib:/usr/local/lib:/opt/amazon/efa/lib:/usr/lib:/usr/
   NVIDIA_VISIBLE_DEVICES=all
   NVIDIA_DRIVER_CAPABILITIES=compute,utility,video
   NVIDIA_PRODUCT_NAME=vLLM
   CUDA_COMPONENT_LIST=crt nvrtc driver-dev culibos-dev cudart cudart-dev nvcc tileiras cupti
   LIBRARY_PATH=/usr/local/cuda/lib64/stubs:
   VLLM_VERSION=0.27.1+93523f72
   CUDA_HOME=/usr/local/cuda
   CPATH=/usr/local/cuda/include:
   TORCH_CUDA_ARCH_LIST=8.0 8.6 9.0 10.0 11.0 12.0+PTX
   TRITON_PTXAS_PATH=/usr/local/cuda/bin/ptxas
   TRITON_CUOBJDUMP_PATH=/usr/local/cuda/bin/cuobjdump
   TRITON_NVDISASM_PATH=/usr/local/cuda/bin/nvdisasm
   TRITON_CUDACRT_PATH=/usr/local/cuda/include
   TRITON_CUDART_PATH=/usr/local/cuda/include
   TRITON_CUPTI_PATH=/usr/local/cuda/include
   PYTORCH_TRITON_VERSION=3.6.0+git5d72932fc5.nv26.3
   PKG_CONFIG_PATH=/opt/ffmpeg-safe/lib/pkgconfig:
   VLLM_FLASH_ATTN_SRC_DIR=/opt/vllm/vllm-flash-attn/
   NVIDIA_VLLM_VERSION=26.08
   NVIDIA_BUILD_ID=409447798
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.038 s
finished: 2026-09-04T21:33:56+00:00
```

```
## 2e: the vLLM, torch and CUDA versions INSIDE the container
$ 
sg docker -c "docker run --rm --device nvidia.com/gpu=all nvcr.io/nvidia/vllm:26.08-py3 python3 -c \"import vllm,torch;print(vllm.__version__,torch.__version__,torch.version.cuda)\""
started: 2026-09-04T21:33:56+00:00
------------------------------------------------------------------------------

==========
== vLLM ==
==========

NVIDIA Release 26.08 (build 409447798)
vLLM Version 0.27.1+93523f72
Container image Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES. All rights reserved.

Various files include modifications (c) NVIDIA CORPORATION & AFFILIATES.  All rights reserved.

GOVERNING TERMS: The software and materials are governed by the NVIDIA Software License Agreement
(found at https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/)
and the Product-Specific Terms for NVIDIA AI Products
(found at https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-ai-products/).

NOTE: CUDA Forward Compatibility mode ENABLED.
  Using CUDA 13.4 driver version 615.65.02 with kernel driver version 580.173.02.
  See https://docs.nvidia.com/deploy/cuda-compatibility/ for details.

NOTE: The SHMEM allocation limit is set to the default of 64MB.  This may be
   insufficient for vLLM.  NVIDIA recommends the use of the following flags:
   docker run --gpus all --ipc=host --ulimit memlock=-1 --ulimit stack=67108864 ...

W0904 21:33:58.238000 1 torch/_opaque_base.py:6] torch._opaque_base is deprecated, use torch._custom_class_base instead
W0904 21:33:58.238000 1 torch/_library/opaque_object.py:288] register_opaque_type is deprecated, use register_custom_class instead
W0904 21:33:58.238000 1 torch/_library/opaque_object.py:211] typ='value' is deprecated, use typ='constant' instead
0.27.1+93523f72.dev 2.14.0a0+4fdf77b940.nv26.08 13.4
------------------------------------------------------------------------------
exit status: 0
elapsed: 3.823 s
finished: 2026-09-04T21:33:59+00:00
```

```
## 2f: does vLLM 0.27.1 inside the container accept every flag the ladder emits? (--help probe, no server started)
$ 
sg docker -c "docker run --rm --entrypoint python3 nvcr.io/nvidia/vllm:26.08-py3 -m vllm.entrypoints.cli.main serve --help" \
  > $SCRATCH/help027.txt 2>&1
echo "help bytes: $(wc -c < $SCRATCH/help027.txt)"
echo
for f in --host --port --served-model-name --revision --tensor-parallel-size \
         --enable-prompt-tokens-details --gpu-memory-utilization --reasoning-parser \
         --max-model-len --max-num-seqs --enable-prefix-caching --scheduling-policy \
         --speculative-config --kv-cache-dtype --enable-auto-tool-choice \
         --tool-call-parser --limit-mm-per-prompt ; do
  if grep -q -- "  $f" $SCRATCH/help027.txt; then
     echo "  PRESENT  $f"
  else
     echo "  ABSENT   $f"
  fi
done
echo
echo "--- reasoning-parser choices offered by 0.27.1 ---"
grep -A4 -- "--reasoning-parser" $SCRATCH/help027.txt | head -12
echo
echo "--- tool-call-parser choices offered by 0.27.1 ---"
grep -A6 -- "--tool-call-parser" $SCRATCH/help027.txt | head -14
started: 2026-09-04T21:34:28+00:00
------------------------------------------------------------------------------
help bytes: 2892

  ABSENT   --host
  ABSENT   --port
  ABSENT   --served-model-name
  ABSENT   --revision
  ABSENT   --tensor-parallel-size
  ABSENT   --enable-prompt-tokens-details
  ABSENT   --gpu-memory-utilization
  ABSENT   --reasoning-parser
  ABSENT   --max-model-len
  ABSENT   --max-num-seqs
  ABSENT   --enable-prefix-caching
  ABSENT   --scheduling-policy
  ABSENT   --speculative-config
  ABSENT   --kv-cache-dtype
  ABSENT   --enable-auto-tool-choice
  ABSENT   --tool-call-parser
  ABSENT   --limit-mm-per-prompt

--- reasoning-parser choices offered by 0.27.1 ---

--- tool-call-parser choices offered by 0.27.1 ---
------------------------------------------------------------------------------
exit status: 0
elapsed: 7.245 s
finished: 2026-09-04T21:34:35+00:00
```

### 2f note: `--entrypoint python3` breaks the image

The first attempt at the help probe used `--entrypoint python3 ... -m
vllm.entrypoints.cli.main serve --help` and failed before printing any help,
even with `--device nvidia.com/gpu=all` attached:

```
INFO 09-04 21:34:33 [importing.py:53] Triton is installed but 0 active driver(s) found (expected 1). Disabling Triton to prevent runtime errors.
W0904 21:34:33.663000 1 torch/utils/cpp_extension.py:178] No CUDA runtime is found, using CUDA_HOME='/usr/local/cuda'
  File "/usr/local/lib/python3.12/dist-packages/vllm/config/device.py", line 56, in __post_init__
RuntimeError: Failed to infer device type, please set the environment variable `VLLM_LOGGING_LEVEL=DEBUG` to turn on verbose logging to help debug the issue.
```

Cause: this image is built against **CUDA 13.4** while the box's kernel driver is
**580.173.02 (CUDA 13.0)**, so it relies on **CUDA forward compatibility**, and the
forward-compat libraries in `/usr/local/cuda/compat` are put on `LD_LIBRARY_PATH`
by `/opt/nvidia/nvidia_entrypoint.sh`. Overriding the entrypoint skips that, the
process links the 13.0 driver stub, and vLLM cannot find a device. **The image's
own entrypoint must not be bypassed on this box.** The banner it prints on every
successful run says so explicitly:

```
NOTE: CUDA Forward Compatibility mode ENABLED.
  Using CUDA 13.4 driver version 615.65.02 with kernel driver version 580.173.02.
```

Redone through the entrypoint:

```
## 2f (redone): flag probe through the image entrypoint
$ 
sg docker -c "docker run --rm --device nvidia.com/gpu=all nvcr.io/nvidia/vllm:26.08-py3 vllm serve --help" \
  > $SCRATCH/help027.txt 2>&1
echo "exit=$? help bytes: $(wc -c < $SCRATCH/help027.txt)"
echo
for f in --host --port --served-model-name --revision --tensor-parallel-size \
         --enable-prompt-tokens-details --gpu-memory-utilization --reasoning-parser \
         --max-model-len --max-num-seqs --enable-prefix-caching --scheduling-policy \
         --speculative-config --kv-cache-dtype --enable-auto-tool-choice \
         --tool-call-parser --limit-mm-per-prompt ; do
  if grep -qE -- "^\s*$f( |,|$)" $SCRATCH/help027.txt; then
     echo "  PRESENT  $f"
  else
     echo "  ABSENT   $f"
  fi
done
started: 2026-09-04T21:35:02+00:00
------------------------------------------------------------------------------
exit=0 help bytes: 5882

  ABSENT   --host
  ABSENT   --port
  ABSENT   --served-model-name
  ABSENT   --revision
  ABSENT   --tensor-parallel-size
  ABSENT   --enable-prompt-tokens-details
  ABSENT   --gpu-memory-utilization
  ABSENT   --reasoning-parser
  ABSENT   --max-model-len
  ABSENT   --max-num-seqs
  ABSENT   --enable-prefix-caching
  ABSENT   --scheduling-policy
  ABSENT   --speculative-config
  ABSENT   --kv-cache-dtype
  ABSENT   --enable-auto-tool-choice
  ABSENT   --tool-call-parser
  ABSENT   --limit-mm-per-prompt
------------------------------------------------------------------------------
exit status: 0
elapsed: 8.117 s
finished: 2026-09-04T21:35:10+00:00
```

```
## 2g: flag probe, `vllm serve --help=all` inside the container (0.27.1)
$ 
sg docker -c "docker run --rm --device nvidia.com/gpu=all nvcr.io/nvidia/vllm:26.08-py3 vllm serve --help=all" \
  > $SCRATCH/helpall.txt 2>&1
echo "help=all bytes: $(wc -c < $SCRATCH/helpall.txt)"
echo
for f in --host --port --served-model-name --revision --tensor-parallel-size \
         --enable-prompt-tokens-details --gpu-memory-utilization --reasoning-parser \
         --max-model-len --max-num-seqs --enable-prefix-caching --scheduling-policy \
         --speculative-config --kv-cache-dtype --enable-auto-tool-choice \
         --tool-call-parser --limit-mm-per-prompt ; do
  if grep -qE -- "^\s*$f([ ,=]|$)" $SCRATCH/helpall.txt; then
     echo "  PRESENT  $f"
  else
     echo "  ABSENT   $f"
  fi
done
echo
echo "--- --reasoning-parser choices ---"
grep -A6 -- "^  --reasoning-parser" $SCRATCH/helpall.txt | head -10
echo
echo "--- --tool-call-parser choices ---"
grep -A8 -- "^  --tool-call-parser" $SCRATCH/helpall.txt | head -12
echo
echo "--- --kv-cache-dtype choices ---"
grep -A6 -- "^  --kv-cache-dtype" $SCRATCH/helpall.txt | head -10
started: 2026-09-04T21:35:24+00:00
------------------------------------------------------------------------------
help=all bytes: 120086

  PRESENT  --host
  PRESENT  --port
  PRESENT  --served-model-name
  PRESENT  --revision
  PRESENT  --tensor-parallel-size
  PRESENT  --enable-prompt-tokens-details
  PRESENT  --gpu-memory-utilization
  PRESENT  --reasoning-parser
  PRESENT  --max-model-len
  PRESENT  --max-num-seqs
  PRESENT  --enable-prefix-caching
  PRESENT  --scheduling-policy
  PRESENT  --speculative-config
  PRESENT  --kv-cache-dtype
  PRESENT  --enable-auto-tool-choice
  PRESENT  --tool-call-parser
  PRESENT  --limit-mm-per-prompt

--- --reasoning-parser choices ---
  --reasoning-parser REASONING_PARSER
                        Select the reasoning parser depending on the model
                        that you're using. This is used to parse the reasoning
                        content into OpenAI API format. (default: )
  --reasoning-parser-plugin REASONING_PARSER_PLUGIN
                        Path to a dynamically reasoning parser plugin that can
                        be dynamically loaded and registered. (default: )

ParallelConfig:
  Configuration for the distributed execution.

--- --tool-call-parser choices ---
  --tool-call-parser {apertus,cohere_command3,cohere_command4,deepseek_v3,deepseek_v31,deepseek_v32,deepseek_v4,ernie45,functiongemma,gemma4,gigachat3,glm45,glm47,granite,granite-20b-fc,granite4,hermes,hunyuan_a13b,hy_v3,inkling,internlm,jamba,kimi_k2,kimi_k3,lfm2,llama3_json,llama4_json,llama4_pythonic,longcat,mimo,minicpm5,minimax_m2,minimax_m3,mistral,olmo3,openai,phi4_mini_json,poolside_v1,pythonic,qwen3_coder,qwen3_xml,seed_oss,step3,step3p5,xlam} or name registered in --tool-parser-plugin
  --tool-parser-plugin TOOL_PARSER_PLUGIN
  --tool-server TOOL_SERVER
  --trust-request-chat-template, --no-trust-request-chat-template
  --uds UDS             Unix domain socket path. If set, host and port
                        arguments are ignored. (default: None)
  --uvicorn-log-level {critical,debug,error,info,trace,warning}
                        Log level for uvicorn. (default: info)


--- --kv-cache-dtype choices ---
  --kv-cache-dtype {auto,bfloat16,float16,fp8,fp8_ds_mla,fp8_e4m3,fp8_e5m2,fp8_inc,fp8_per_token_head,int4_per_token_head,int8_per_token_head,nvfp4,turboquant_3bit_nc,turboquant_4bit_nc,turboquant_k3v4_nc,turboquant_k8v4}
                        Data type for kv cache storage. If "auto", will use
                        model data type. CUDA 11.8+ supports fp8 (=fp8_e4m3)
                        and fp8_e5m2. ROCm (AMD GPU) supports fp8 (=fp8_e4m3).
                        Intel Gaudi (HPU) supports fp8 (using fp8_inc). Some
                        models (namely DeepSeekV3.2) default to fp8, set to
                        bfloat16 to use bfloat16 instead, this is an invalid
--
  --kv-cache-dtype-skip-layers KV_CACHE_DTYPE_SKIP_LAYERS [KV_CACHE_DTYPE_SKIP_LAYERS ...]
                        Layer patterns to skip KV cache quantization. Accepts
------------------------------------------------------------------------------
exit status: 0
elapsed: 7.996 s
finished: 2026-09-04T21:35:32+00:00
```

```
## 2h: is the model architecture and the qwen3 reasoning parser known to 0.27.1?
$ 
cat > $SCRATCH/reg.py <<"PY"
import json, glob, os
print("--- transformers version ---")
import transformers; print(transformers.__version__)
print()
print("--- the checkpoint config on disk ---")
g = glob.glob("/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/*/config.json")
print(g)
cfg = json.load(open(g[0]))
arch = cfg.get("architectures")
print("architectures :", arch)
print("model_type    :", cfg.get("model_type"))
print("quant         :", json.dumps(cfg.get("quantization_config"))[:200])
print()
print("--- is that architecture in the 0.27.1 registry? ---")
from vllm.model_executor.models.registry import ModelRegistry
names = ModelRegistry.get_supported_archs()
for a in arch:
    print("  %-40s %s" % (a, "SUPPORTED" if a in names else "*** NOT SUPPORTED ***"))
print("  qwen-ish archs known to 0.27.1:", sorted(n for n in names if "Qwen3" in n))
print()
print("--- reasoning parsers registered in 0.27.1 ---")
from vllm.reasoning import ReasoningParserManager
print(sorted(ReasoningParserManager.reasoning_parsers.keys()))
PY
sg docker -c "docker run --rm --device nvidia.com/gpu=all --network host --ipc=host --user 1000:1000 -e HOME=/tmp -e HF_HOME=/hf -e HF_HUB_OFFLINE=1 -v /home/ryan/.cache/huggingface:/hf -v $SCRATCH/reg.py:/reg.py:ro nvcr.io/nvidia/vllm:26.08-py3 python3 /reg.py"
started: 2026-09-04T21:35:52+00:00
------------------------------------------------------------------------------

==========
== vLLM ==
==========

NVIDIA Release 26.08 (build 409447798)
vLLM Version 0.27.1+93523f72
Container image Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES. All rights reserved.

Various files include modifications (c) NVIDIA CORPORATION & AFFILIATES.  All rights reserved.

GOVERNING TERMS: The software and materials are governed by the NVIDIA Software License Agreement
(found at https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/)
and the Product-Specific Terms for NVIDIA AI Products
(found at https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-ai-products/).

NOTE: CUDA Forward Compatibility mode ENABLED.
  Using CUDA 13.4 driver version 615.65.02 with kernel driver version 580.173.02.
  See https://docs.nvidia.com/deploy/cuda-compatibility/ for details.

W0904 21:35:54.765000 1 usr/local/lib/python3.12/dist-packages/torch/_opaque_base.py:6] torch._opaque_base is deprecated, use torch._custom_class_base instead
W0904 21:35:54.765000 1 usr/local/lib/python3.12/dist-packages/torch/_library/opaque_object.py:288] register_opaque_type is deprecated, use register_custom_class instead
W0904 21:35:54.766000 1 usr/local/lib/python3.12/dist-packages/torch/_library/opaque_object.py:211] typ='value' is deprecated, use typ='constant' instead
--- transformers version ---
5.14.1

--- the checkpoint config on disk ---
['/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f/config.json']
architectures : ['Qwen3_5ForConditionalGeneration']
model_type    : qwen3_5
quant         : {"config_groups": {"group_0": {"format": "float-quantized", "input_activations": {"actorder": null, "block_structure": null, "dynamic": true, "group_size": null, "num_bits": 8, "observer": null, "obse

--- is that architecture in the 0.27.1 registry? ---
  Qwen3_5ForConditionalGeneration          SUPPORTED
  qwen-ish archs known to 0.27.1: ['ColQwen3', 'ColQwen3_5', 'Eagle3Qwen3ForCausalLM', 'Eagle3Qwen3vlForCausalLM', 'OpsColQwen3Model', 'PeagleQwen3ForCausalLM', 'Qwen3ASRForConditionalGeneration', 'Qwen3ASRForcedAlignerForTokenClassification', 'Qwen3ASRRealtimeGeneration', 'Qwen3DSparkModel', 'Qwen3ForCausalLM', 'Qwen3MoeForCausalLM', 'Qwen3NextForCausalLM', 'Qwen3NextMTP', 'Qwen3OmniMoeForConditionalGeneration', 'Qwen3VLForConditionalGeneration', 'Qwen3VLMoeForConditionalGeneration', 'Qwen3VLNemotronEmbedModel', 'Qwen3_5ForCausalLM', 'Qwen3_5ForConditionalGeneration', 'Qwen3_5MTP', 'Qwen3_5MoeForCausalLM', 'Qwen3_5MoeForConditionalGeneration', 'Qwen3_5MoeMTP', 'VoyageQwen3BidirectionalEmbedModel']

--- reasoning parsers registered in 0.27.1 ---
[]
------------------------------------------------------------------------------
exit status: 0
elapsed: 5.833 s
finished: 2026-09-04T21:35:58+00:00
```

### 2i: fixes made to the `RUNTIME=docker` branch of `bench/01/vllm/serve.sh`

Task 01 wrote that branch from the scoping note and never ran it. It would not
have worked here. Five changes, each forced by something measured on this box;
the full rationale is in the comment block above `run_docker()` in the script.

| # | was | now | why |
|---|---|---|---|
| 1 | `--gpus all` | `--device nvidia.com/gpu=all` | no `nvidia` OCI runtime is registered on gx10-1 and there is no `daemon.json`; the mechanism that exists is the CDI spec at `/var/run/cdi/nvidia.yaml` (`gpu-check.txt` steps 1b–1d, 5b). `--gpus all` also works here because Docker 29.2.1 falls back to CDI, but `--device` names what is actually present. |
| 2 | `-p 8000:8000` | `--network host` | the server binds `$HOST` = `127.0.0.1`, which inside a bridge container is the *container's* loopback; a published port would map to nothing. Host networking makes `127.0.0.1:8000` the same socket inside and out, so the battery, `warmup.py` and `/health` address the container byte-for-byte as they address the native server. |
| 3 | `-v $HOME/.cache/huggingface:/root/.cache/huggingface` | `-v $HOME/.cache/huggingface:/hf` + `-e HF_HOME=/hf` + `-e HF_HUB_OFFLINE=1` | the 23.4 GB checkpoint is already on disk. Binding to `/root/.cache` only works if the container process is root and its `$HOME` is `/root` — see change 4, where it is neither. `HF_HOME` is explicit instead. `HF_HUB_OFFLINE=1` stops the hub being contacted to revalidate a revision that is already local. |
| 4 | (ran as root) | `--user "$(id -u):$(id -g "$(id -un)")"`, `-e HOME=/tmp` | with the cache mounted read-write a root process would leave root-owned files inside ryan's `~/.cache/huggingface` that this session could not remove — a CLAUDE.md violation waiting to happen. The gid comes from the **passwd entry**, not `id -g`: under `sg docker -c …` the effective gid is `docker` (988) and files would come out group-docker. `HOME=/tmp` because vLLM writes its `torch.compile` cache to `$HOME/.cache/vllm` and `/root` is not writable by uid 1000; `/tmp` is 1777 inside the container. A side effect worth stating: the container therefore does **not** share the native run's compile cache, so neither engine can warm or poison the other's artefacts — which is what a cross-check wants. |
| 5 | `--ipc=host --shm-size=16g` | `--ipc=host` | `--shm-size` is ignored when `--ipc=host` is given; passing both is noise. The image's own banner asks for `--ipc=host` for exactly this reason ("The SHMEM allocation limit is set to the default of 64MB. This may be insufficient for vLLM"). |

A sixth change is in the shared part of the script, not the docker branch:
**`DROP_FLAGS`**, a space-separated list of long options to remove from the
assembled command line (with their value). It exists so that Part G could drop
flags the older engine rejects one at a time without editing the ladder. It is
empty by default and provably inert on the native path: `DRY_RUN=1` output for
`STEP=1…8` is byte-identical to the pre-edit script (checked, all eight steps).
In the event **nothing had to be dropped** — see 2g — so it was never used for a
real run.


```
## 2j: the command the docker branch produces (DRY_RUN, nothing started)
$ 
cd /home/ryan/Repos/Hexapod
sg docker -c "DRY_RUN=1 RUNTIME=docker STEP=7 GPU_MEM_UTIL=0.50 LOG=/dev/null bash bench/01/vllm/serve.sh" | tr " " "\n" | sed "s/^/  /"
started: 2026-09-04T21:36:28+00:00
------------------------------------------------------------------------------
  COMMAND:
  docker
  run
  --rm
  --name
  vllm-a-step7
  --device
  nvidia.com/gpu=all
  --network
  host
  --ipc=host
  --user
  1000:1000
  -e
  HOME=/tmp
  -e
  HF_HOME=/hf
  -e
  HF_HUB_OFFLINE=1
  -v
  /home/ryan/.cache/huggingface:/hf
  nvcr.io/nvidia/vllm:26.08-py3
  vllm
  serve
  unsloth/Qwen3.8-27B-NVFP4
  --host
  127.0.0.1
  --port
  8000
  --served-model-name
  tier-a
  --revision
  57926baca9a82b4d6906b43f2750d55315f5b10f
  --tensor-parallel-size
  1
  --enable-prompt-tokens-details
  --gpu-memory-utilization
  0.50
  --reasoning-parser
  qwen3
  --max-model-len
  65536
  --max-num-seqs
  8
  --enable-prefix-caching
  --scheduling-policy
  priority
  --speculative-config
  \{\"method\":\"mtp\"\,\"num_speculative_tokens\":3\}
  --kv-cache-dtype
  fp8
  --enable-auto-tool-choice
  --tool-call-parser
  qwen3_coder
  --limit-mm-per-prompt
  \{\"image\":4\}
  
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.115 s
finished: 2026-09-04T21:36:28+00:00
```

```
## 2k: start Tier A step 7 (MTP n=3) in the container
$ 
cd /home/ryan/Repos/Hexapod
echo "T0=$(date -Is)  epoch=$(date +%s)" | tee $SCRATCH/t0
sg docker -c "RUNTIME=docker STEP=7 GPU_MEM_UTIL=0.50 DETACH=1 LOG=/home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log bash bench/01/vllm/serve.sh"
sleep 20
echo "--- docker ps ---"
sg docker -c "docker ps --format \"table {{.Names}}\t{{.Status}}\t{{.Image}}\""
started: 2026-09-04T21:36:36+00:00
------------------------------------------------------------------------------
T0=2026-09-04T21:36:36+00:00  epoch=1788557796
detached: pgid 1170100 -> /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log
--- docker ps ---
NAMES          STATUS          IMAGE
vllm-a-step7   Up 19 seconds   nvcr.io/nvidia/vllm:26.08-py3
------------------------------------------------------------------------------
exit status: 0
elapsed: 20.056 s
finished: 2026-09-04T21:36:56+00:00
```

```
## 2l: it serves. Time to ready, and every line that matters from the container start-up log
$ 
echo "T0 (docker run issued)  : 2026-09-04T21:36:36+00:00"
echo "/health 200             : 2026-09-04T21:43:07+00:00"
echo "TIME TO READY           : 391 s"
echo
echo "== every flag was ACCEPTED: 0.27.1 rejected NOTHING. non-default args as the server parsed them =="
grep -m1 "non-default args" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^.*non-default args: //"
echo
echo "== NVFP4 / quantization =="
grep -iE "nvfp4|modelopt|compressed.tensors|quantization|Using .* data type to store kv" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /" | head -20
echo
echo "== architecture / MTP / mamba =="
grep -iE "Resolved architecture|attention block size|Mamba cache|speculative|max model len" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /" | head -20
echo
echo "== DeepGEMM / FlashInfer / CUTLASS / sm_12x / triton / attention backend =="
grep -iE "deep_?gemm|flashinfer|cutlass|sm_?12[01]|sm120|compute capab|Using .*backend|triton|ninja|nvcc" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /" | head -40
echo
echo "== torch.compile / cudagraph / memory profile / KV pool =="
grep -iE "torch.compile|Compiling|graph capturing|Capturing|GPU KV cache size|Maximum concurrency|memory usage|init engine|Available KV cache memory|model weights take" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /" | head -30
echo
echo "== warnings and errors =="
grep -iE "^\(.*\) (WARNING|ERROR)|Traceback" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /" | head -30
started: 2026-09-04T21:43:30+00:00
------------------------------------------------------------------------------
T0 (docker run issued)  : 2026-09-04T21:36:36+00:00
/health 200             : 2026-09-04T21:43:07+00:00
TIME TO READY           : 391 s

== every flag was ACCEPTED: 0.27.1 rejected NOTHING. non-default args as the server parsed them ==
{'model_tag': 'unsloth/Qwen3.8-27B-NVFP4', 'enable_auto_tool_choice': True, 'tool_call_parser': 'qwen3_coder', 'enable_prompt_tokens_details': True, 'host': '127.0.0.1', 'model': 'unsloth/Qwen3.8-27B-NVFP4', 'revision': '57926baca9a82b4d6906b43f2750d55315f5b10f', 'max_model_len': 65536, 'served_model_name': ['tier-a'], 'reasoning_parser': 'qwen3', 'gpu_memory_utilization': 0.5, 'kv_cache_dtype': 'fp8', 'enable_prefix_caching': True, 'limit_mm_per_prompt': {'image': 4}, 'max_num_seqs': 8, 'scheduling_policy': 'priority', 'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 3}}

== NVFP4 / quantization ==
  model    : unsloth/Qwen3.8-27B-NVFP4 @ 57926baca9a82b4d6906b43f2750d55315f5b10f
  model    : unsloth/Qwen3.8-27B-NVFP4 @ 57926baca9a82b4d6906b43f2750d55315f5b10f
  COMMAND: docker run --rm --name vllm-a-step7 --device nvidia.com/gpu=all --network host --ipc=host --user 1000:1000 -e HOME=/tmp -e HF_HOME=/hf -e HF_HUB_OFFLINE=1 -v /home/ryan/.cache/huggingface:/hf nvcr.io/nvidia/vllm:26.08-py3 vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 --served-model-name tier-a --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority --speculative-config \{\"method\":\"mtp\"\,\"num_speculative_tokens\":3\} --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt \{\"image\":4\} 
  COMMAND: docker run --rm --name vllm-a-step7 --device nvidia.com/gpu=all --network host --ipc=host --user 1000:1000 -e HOME=/tmp -e HF_HOME=/hf -e HF_HUB_OFFLINE=1 -v /home/ryan/.cache/huggingface:/hf nvcr.io/nvidia/vllm:26.08-py3 vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 --served-model-name tier-a --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority --speculative-config \{\"method\":\"mtp\"\,\"num_speculative_tokens\":3\} --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt \{\"image\":4\} 
  (APIServer pid=1) INFO 09-04 21:36:43 [api_utils.py:345]   █▄█▀ █     █     █     █  model   unsloth/Qwen3.8-27B-NVFP4
  (APIServer pid=1) INFO 09-04 21:36:43 [api_utils.py:273] non-default args: {'model_tag': 'unsloth/Qwen3.8-27B-NVFP4', 'enable_auto_tool_choice': True, 'tool_call_parser': 'qwen3_coder', 'enable_prompt_tokens_details': True, 'host': '127.0.0.1', 'model': 'unsloth/Qwen3.8-27B-NVFP4', 'revision': '57926baca9a82b4d6906b43f2750d55315f5b10f', 'max_model_len': 65536, 'served_model_name': ['tier-a'], 'reasoning_parser': 'qwen3', 'gpu_memory_utilization': 0.5, 'kv_cache_dtype': 'fp8', 'enable_prefix_caching': True, 'limit_mm_per_prompt': {'image': 4}, 'max_num_seqs': 8, 'scheduling_policy': 'priority', 'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 3}}
  (APIServer pid=1) INFO 09-04 21:36:43 [arg_utils.py:805] HF_HUB_OFFLINE is True, replace model_id [unsloth/Qwen3.8-27B-NVFP4] to model_path [/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f]
  (APIServer pid=1) INFO 09-04 21:36:51 [cache.py:296] Using fp8 data type to store kv cache. It reduces the GPU memory footprint and boosts the performance. Meanwhile, it may cause accuracy drop without a proper scaling factor
  (APIServer pid=1) WARNING 09-04 21:36:57 [registry.py:117] Model /hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f is treated as multimodal but has no registered multimodal processor; running in text-only mode.
  (EngineCore pid=591) INFO 09-04 21:37:10 [core.py:121] Initializing a V1 LLM engine (v0.27.1+93523f72.dev) with config: model='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', speculative_config=SpeculativeConfig(method='mtp', model='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', num_spec_tokens=3), tokenizer='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', skip_tokenizer_init=False, tokenizer_mode=auto, revision=57926baca9a82b4d6906b43f2750d55315f5b10f, tokenizer_revision=57926baca9a82b4d6906b43f2750d55315f5b10f, trust_remote_code=False, dtype=torch.bfloat16, max_seq_len=65536, download_dir=None, load_format=auto, tensor_parallel_size=1, pipeline_parallel_size=1, data_parallel_size=1, decode_context_parallel_size=1, dcp_comm_backend=ag_rs, disable_custom_all_reduce=False, quantization=compressed-tensors, quantization_config=None, enforce_eager=False, enable_return_routed_experts=False, kv_cache_dtype=fp8, device_config=cuda, structured_outputs_config=StructuredOutputsConfig(backend='auto', disable_any_whitespace=False, disable_additional_properties=False, reasoning_parser='qwen3', reasoning_parser_plugin='', enable_in_reasoning=False), observability_config=ObservabilityConfig(show_hidden_metrics_for_version=None, otlp_traces_endpoint=None, collect_detailed_traces=None, kv_cache_metrics=False, kv_cache_metrics_sample=0.01, cudagraph_metrics=False, enable_layerwise_nvtx_tracing=False, enable_mfu_metrics=False, enable_mm_processor_stats=False, enable_logging_iteration_details=False, jit_monitor_mode='warn', jit_monitor_verbose=False), seed=0, served_model_name=tier-a, enable_prefix_caching=True, enable_chunked_prefill=True, pooler_config=None, compilation_config={'mode': <CompilationMode.VLLM_COMPILE: 3>, 'debug_dump_path': None, 'cache_dir': '', 'compile_cache_save_format': 'binary', 'backend': 'inductor', 'custom_ops': ['none'], 'ir_enable_torch_wrap': True, 'splitting_ops': ['vllm::unified_attention_with_output', 'vllm::unified_mla_attention_with_output', 'vllm::mamba_mixer2', 'vllm::mamba_mixer', 'vllm::short_conv', 'vllm::linear_attention', 'vllm::qwen_gdn_attention_core', 'vllm::gdn_attention_core_xpu', 'vllm::olmo_hybrid_gdn_full_forward', 'vllm::sparse_attn_indexer', 'vllm::rocm_aiter_sparse_attn_indexer', 'vllm::deepseek_v4_attention', 'vllm::hpc_rope_norm_forward', 'vllm::unified_kv_cache_update', 'vllm::unified_mla_kv_cache_update'], 'compile_mm_encoder': False, 'cudagraph_mm_encoder': False, 'encoder_cudagraph_token_budgets': [], 'encoder_cudagraph_max_vision_items_per_batch': 0, 'encoder_cudagraph_max_frames_per_batch': None, 'compile_sizes': [], 'compile_ranges_endpoints': [2048], 'inductor_compile_config': {'enable_auto_functionalized_v2': False, 'combo_kernels': True, 'benchmark_combo_kernel': True}, 'inductor_passes': {}, 'cudagraph_mode': <CUDAGraphMode.FULL_AND_PIECEWISE: (2, 1)>, 'cudagraph_num_of_warmups': 1, 'cudagraph_capture_sizes': [1, 2, 4, 8, 16, 24, 32, 40, 48, 56, 64], 'cudagraph_copy_inputs': False, 'cudagraph_specialize_lora': True, 'use_inductor_graph_partition': False, 'pass_config': {'fuse_norm_quant': False, 'fuse_act_quant': False, 'fuse_attn_quant': False, 'enable_sp': False, 'fuse_gemm_comms': False, 'fuse_allreduce_rms': False, 'enable_qk_norm_rope_fusion': False, 'fuse_rope_kvcache_cat_mla': False, 'fuse_act_padding': False, 'fuse_qk_norm_rope_kvcache': False}, 'max_cudagraph_capture_size': 64, 'dynamic_shapes_config': {'type': <DynamicShapesType.BACKED: 'backed'>, 'evaluate_guards': False, 'assume_32_bit_indexing': False}, 'local_cache_dir': None, 'fast_moe_cold_start': False, 'static_all_moe_layers': []}, kernel_config=KernelConfig(ir_op_priority=IrOpPriorityConfig(rms_norm=['native'], fused_add_rms_norm=['native']), enable_flashinfer_autotune=True, enable_cutedsl_warmup=True, enable_jit_warmup=True, enable_bf16x3_router_gemm=False, moe_backend='auto', linear_backend='auto')
  (EngineCore pid=591) INFO 09-04 21:37:20 [gpu_model_runner.py:5308] Starting to load model /hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f...
  (EngineCore pid=591) INFO 09-04 21:37:20 [__init__.py:1077] Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM

== architecture / MTP / mamba ==
  COMMAND: docker run --rm --name vllm-a-step7 --device nvidia.com/gpu=all --network host --ipc=host --user 1000:1000 -e HOME=/tmp -e HF_HOME=/hf -e HF_HUB_OFFLINE=1 -v /home/ryan/.cache/huggingface:/hf nvcr.io/nvidia/vllm:26.08-py3 vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 --served-model-name tier-a --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority --speculative-config \{\"method\":\"mtp\"\,\"num_speculative_tokens\":3\} --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt \{\"image\":4\} 
  COMMAND: docker run --rm --name vllm-a-step7 --device nvidia.com/gpu=all --network host --ipc=host --user 1000:1000 -e HOME=/tmp -e HF_HOME=/hf -e HF_HUB_OFFLINE=1 -v /home/ryan/.cache/huggingface:/hf nvcr.io/nvidia/vllm:26.08-py3 vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 --served-model-name tier-a --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority --speculative-config \{\"method\":\"mtp\"\,\"num_speculative_tokens\":3\} --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt \{\"image\":4\} 
  (APIServer pid=1) INFO 09-04 21:36:43 [api_utils.py:273] non-default args: {'model_tag': 'unsloth/Qwen3.8-27B-NVFP4', 'enable_auto_tool_choice': True, 'tool_call_parser': 'qwen3_coder', 'enable_prompt_tokens_details': True, 'host': '127.0.0.1', 'model': 'unsloth/Qwen3.8-27B-NVFP4', 'revision': '57926baca9a82b4d6906b43f2750d55315f5b10f', 'max_model_len': 65536, 'served_model_name': ['tier-a'], 'reasoning_parser': 'qwen3', 'gpu_memory_utilization': 0.5, 'kv_cache_dtype': 'fp8', 'enable_prefix_caching': True, 'limit_mm_per_prompt': {'image': 4}, 'max_num_seqs': 8, 'scheduling_policy': 'priority', 'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 3}}
  (APIServer pid=1) INFO 09-04 21:36:50 [model.py:645] Resolved architecture: Qwen3_5ForConditionalGeneration
  (APIServer pid=1) INFO 09-04 21:36:50 [model.py:1883] Using max model len 65536
  (APIServer pid=1) INFO 09-04 21:36:57 [model.py:645] Resolved architecture: Qwen3_5MTP
  (APIServer pid=1) INFO 09-04 21:36:57 [model.py:1883] Using max model len 262144
  (APIServer pid=1) WARNING 09-04 21:36:57 [speculative.py:912] Enabling num_speculative_tokens > 1 will run multiple times of forward on same MTP layer,which may result in lower acceptance rate
  (APIServer pid=1) INFO 09-04 21:36:57 [speculative.py:1157] Overriding draft model max model len from 262144 to 65536
  (APIServer pid=1) WARNING 09-04 21:36:57 [config.py:618] Mamba cache mode is set to 'align' for Qwen3_5ForConditionalGeneration by default when prefix caching is enabled
  (APIServer pid=1) INFO 09-04 21:36:57 [config.py:638] Warning: Prefix caching in Mamba cache 'align' mode is currently enabled. Its support for Mamba layers is experimental. Please report any issues you may observe.
  (APIServer pid=1) WARNING 09-04 21:36:57 [vllm.py:1757] max_num_scheduled_tokens is set to 2048 based on the speculative decoding settings. This may lead to suboptimal performance. Consider increasing max_num_batched_tokens to accommodate the additional draft token slots, or decrease num_speculative_tokens or max_num_seqs.
  (EngineCore pid=591) INFO 09-04 21:37:10 [core.py:121] Initializing a V1 LLM engine (v0.27.1+93523f72.dev) with config: model='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', speculative_config=SpeculativeConfig(method='mtp', model='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', num_spec_tokens=3), tokenizer='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', skip_tokenizer_init=False, tokenizer_mode=auto, revision=57926baca9a82b4d6906b43f2750d55315f5b10f, tokenizer_revision=57926baca9a82b4d6906b43f2750d55315f5b10f, trust_remote_code=False, dtype=torch.bfloat16, max_seq_len=65536, download_dir=None, load_format=auto, tensor_parallel_size=1, pipeline_parallel_size=1, data_parallel_size=1, decode_context_parallel_size=1, dcp_comm_backend=ag_rs, disable_custom_all_reduce=False, quantization=compressed-tensors, quantization_config=None, enforce_eager=False, enable_return_routed_experts=False, kv_cache_dtype=fp8, device_config=cuda, structured_outputs_config=StructuredOutputsConfig(backend='auto', disable_any_whitespace=False, disable_additional_properties=False, reasoning_parser='qwen3', reasoning_parser_plugin='', enable_in_reasoning=False), observability_config=ObservabilityConfig(show_hidden_metrics_for_version=None, otlp_traces_endpoint=None, collect_detailed_traces=None, kv_cache_metrics=False, kv_cache_metrics_sample=0.01, cudagraph_metrics=False, enable_layerwise_nvtx_tracing=False, enable_mfu_metrics=False, enable_mm_processor_stats=False, enable_logging_iteration_details=False, jit_monitor_mode='warn', jit_monitor_verbose=False), seed=0, served_model_name=tier-a, enable_prefix_caching=True, enable_chunked_prefill=True, pooler_config=None, compilation_config={'mode': <CompilationMode.VLLM_COMPILE: 3>, 'debug_dump_path': None, 'cache_dir': '', 'compile_cache_save_format': 'binary', 'backend': 'inductor', 'custom_ops': ['none'], 'ir_enable_torch_wrap': True, 'splitting_ops': ['vllm::unified_attention_with_output', 'vllm::unified_mla_attention_with_output', 'vllm::mamba_mixer2', 'vllm::mamba_mixer', 'vllm::short_conv', 'vllm::linear_attention', 'vllm::qwen_gdn_attention_core', 'vllm::gdn_attention_core_xpu', 'vllm::olmo_hybrid_gdn_full_forward', 'vllm::sparse_attn_indexer', 'vllm::rocm_aiter_sparse_attn_indexer', 'vllm::deepseek_v4_attention', 'vllm::hpc_rope_norm_forward', 'vllm::unified_kv_cache_update', 'vllm::unified_mla_kv_cache_update'], 'compile_mm_encoder': False, 'cudagraph_mm_encoder': False, 'encoder_cudagraph_token_budgets': [], 'encoder_cudagraph_max_vision_items_per_batch': 0, 'encoder_cudagraph_max_frames_per_batch': None, 'compile_sizes': [], 'compile_ranges_endpoints': [2048], 'inductor_compile_config': {'enable_auto_functionalized_v2': False, 'combo_kernels': True, 'benchmark_combo_kernel': True}, 'inductor_passes': {}, 'cudagraph_mode': <CUDAGraphMode.FULL_AND_PIECEWISE: (2, 1)>, 'cudagraph_num_of_warmups': 1, 'cudagraph_capture_sizes': [1, 2, 4, 8, 16, 24, 32, 40, 48, 56, 64], 'cudagraph_copy_inputs': False, 'cudagraph_specialize_lora': True, 'use_inductor_graph_partition': False, 'pass_config': {'fuse_norm_quant': False, 'fuse_act_quant': False, 'fuse_attn_quant': False, 'enable_sp': False, 'fuse_gemm_comms': False, 'fuse_allreduce_rms': False, 'enable_qk_norm_rope_fusion': False, 'fuse_rope_kvcache_cat_mla': False, 'fuse_act_padding': False, 'fuse_qk_norm_rope_kvcache': False}, 'max_cudagraph_capture_size': 64, 'dynamic_shapes_config': {'type': <DynamicShapesType.BACKED: 'backed'>, 'evaluate_guards': False, 'assume_32_bit_indexing': False}, 'local_cache_dir': None, 'fast_moe_cold_start': False, 'static_all_moe_layers': []}, kernel_config=KernelConfig(ir_op_priority=IrOpPriorityConfig(rms_norm=['native'], fused_add_rms_norm=['native']), enable_flashinfer_autotune=True, enable_cutedsl_warmup=True, enable_jit_warmup=True, enable_bf16x3_router_gemm=False, moe_backend='auto', linear_backend='auto')
  (EngineCore pid=591) WARNING 09-04 21:37:15 [__init__.py:205] min_p and logit_bias parameters won't work with speculative decoding.
  (EngineCore pid=591) WARNING 09-04 21:39:37 [vllm.py:1757] max_num_scheduled_tokens is set to 2048 based on the speculative decoding settings. This may lead to suboptimal performance. Consider increasing max_num_batched_tokens to accommodate the additional draft token slots, or decrease num_speculative_tokens or max_num_seqs.
  (EngineCore pid=591) INFO 09-04 21:40:03 [interface.py:911] Setting attention block size to 1600 tokens to ensure that attention page size is >= mamba page size.

== DeepGEMM / FlashInfer / CUTLASS / sm_12x / triton / attention backend ==
  (EngineCore pid=591) INFO 09-04 21:37:10 [core.py:121] Initializing a V1 LLM engine (v0.27.1+93523f72.dev) with config: model='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', speculative_config=SpeculativeConfig(method='mtp', model='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', num_spec_tokens=3), tokenizer='/hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f', skip_tokenizer_init=False, tokenizer_mode=auto, revision=57926baca9a82b4d6906b43f2750d55315f5b10f, tokenizer_revision=57926baca9a82b4d6906b43f2750d55315f5b10f, trust_remote_code=False, dtype=torch.bfloat16, max_seq_len=65536, download_dir=None, load_format=auto, tensor_parallel_size=1, pipeline_parallel_size=1, data_parallel_size=1, decode_context_parallel_size=1, dcp_comm_backend=ag_rs, disable_custom_all_reduce=False, quantization=compressed-tensors, quantization_config=None, enforce_eager=False, enable_return_routed_experts=False, kv_cache_dtype=fp8, device_config=cuda, structured_outputs_config=StructuredOutputsConfig(backend='auto', disable_any_whitespace=False, disable_additional_properties=False, reasoning_parser='qwen3', reasoning_parser_plugin='', enable_in_reasoning=False), observability_config=ObservabilityConfig(show_hidden_metrics_for_version=None, otlp_traces_endpoint=None, collect_detailed_traces=None, kv_cache_metrics=False, kv_cache_metrics_sample=0.01, cudagraph_metrics=False, enable_layerwise_nvtx_tracing=False, enable_mfu_metrics=False, enable_mm_processor_stats=False, enable_logging_iteration_details=False, jit_monitor_mode='warn', jit_monitor_verbose=False), seed=0, served_model_name=tier-a, enable_prefix_caching=True, enable_chunked_prefill=True, pooler_config=None, compilation_config={'mode': <CompilationMode.VLLM_COMPILE: 3>, 'debug_dump_path': None, 'cache_dir': '', 'compile_cache_save_format': 'binary', 'backend': 'inductor', 'custom_ops': ['none'], 'ir_enable_torch_wrap': True, 'splitting_ops': ['vllm::unified_attention_with_output', 'vllm::unified_mla_attention_with_output', 'vllm::mamba_mixer2', 'vllm::mamba_mixer', 'vllm::short_conv', 'vllm::linear_attention', 'vllm::qwen_gdn_attention_core', 'vllm::gdn_attention_core_xpu', 'vllm::olmo_hybrid_gdn_full_forward', 'vllm::sparse_attn_indexer', 'vllm::rocm_aiter_sparse_attn_indexer', 'vllm::deepseek_v4_attention', 'vllm::hpc_rope_norm_forward', 'vllm::unified_kv_cache_update', 'vllm::unified_mla_kv_cache_update'], 'compile_mm_encoder': False, 'cudagraph_mm_encoder': False, 'encoder_cudagraph_token_budgets': [], 'encoder_cudagraph_max_vision_items_per_batch': 0, 'encoder_cudagraph_max_frames_per_batch': None, 'compile_sizes': [], 'compile_ranges_endpoints': [2048], 'inductor_compile_config': {'enable_auto_functionalized_v2': False, 'combo_kernels': True, 'benchmark_combo_kernel': True}, 'inductor_passes': {}, 'cudagraph_mode': <CUDAGraphMode.FULL_AND_PIECEWISE: (2, 1)>, 'cudagraph_num_of_warmups': 1, 'cudagraph_capture_sizes': [1, 2, 4, 8, 16, 24, 32, 40, 48, 56, 64], 'cudagraph_copy_inputs': False, 'cudagraph_specialize_lora': True, 'use_inductor_graph_partition': False, 'pass_config': {'fuse_norm_quant': False, 'fuse_act_quant': False, 'fuse_attn_quant': False, 'enable_sp': False, 'fuse_gemm_comms': False, 'fuse_allreduce_rms': False, 'enable_qk_norm_rope_fusion': False, 'fuse_rope_kvcache_cat_mla': False, 'fuse_act_padding': False, 'fuse_qk_norm_rope_kvcache': False}, 'max_cudagraph_capture_size': 64, 'dynamic_shapes_config': {'type': <DynamicShapesType.BACKED: 'backed'>, 'evaluate_guards': False, 'assume_32_bit_indexing': False}, 'local_cache_dir': None, 'fast_moe_cold_start': False, 'static_all_moe_layers': []}, kernel_config=KernelConfig(ir_op_priority=IrOpPriorityConfig(rms_norm=['native'], fused_add_rms_norm=['native']), enable_flashinfer_autotune=True, enable_cutedsl_warmup=True, enable_jit_warmup=True, enable_bf16x3_router_gemm=False, moe_backend='auto', linear_backend='auto')
  (EngineCore pid=591) INFO 09-04 21:37:15 [topk_topp_sampler.py:62] Using FlashInfer for top-p & top-k sampling.
  (EngineCore pid=591) INFO 09-04 21:37:20 [cuda.py:541] Using backend AttentionBackendEnum.FLASH_ATTN for vit attention
  (EngineCore pid=591) INFO 09-04 21:37:20 [mm_encoder_attention.py:375] Using AttentionBackendEnum.FLASH_ATTN for MMEncoderAttention.
  (EngineCore pid=591) INFO 09-04 21:37:20 [__init__.py:665] Selected CutlassFP8ScaledMMLinearKernel for CompressedTensorsW8A8Fp8
  (EngineCore pid=591) INFO 09-04 21:37:20 [deep_gemm.py:175] deep_gemm not found in site-packages, trying vendored vllm.third_party.deep_gemm
  (EngineCore pid=591) INFO 09-04 21:37:20 [deep_gemm.py:202] DeepGEMM PDL enabled on vllm.third_party.deep_gemm.
  (EngineCore pid=591) INFO 09-04 21:37:20 [deep_gemm.py:120] DeepGEMM E8M0 enabled on current platform.
  (EngineCore pid=591) INFO 09-04 21:37:20 [qwen_gdn_linear_attn.py:150] Using Triton/FLA GDN prefill kernel (requested=auto, head_k_dim=128).
  (EngineCore pid=591) INFO 09-04 21:37:20 [__init__.py:1077] Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM
  (EngineCore pid=591) INFO 09-04 21:37:21 [cuda.py:482] Using FLASHINFER attention backend out of potential backends: ['FLASHINFER', 'TRITON_ATTN'].
  (EngineCore pid=591) WARNING 09-04 21:42:20 [compilation.py:1458] CUDAGraphMode.FULL_AND_PIECEWISE is not supported with spec-decode for attention backend FlashInferBackend (support: AttentionCGSupport.UNIFORM_SINGLE_TOKEN_DECODE); setting cudagraph_mode=PIECEWISE
  (EngineCore pid=591) INFO 09-04 21:42:20 [flashinfer.py:824] FlashInfer resolved query dtypes: prefill=torch.bfloat16, decode=torch.bfloat16, decode_backend=flashinfer-native, kv_cache_dtype=torch.float8_e4m3fn, arch=sm121
  (EngineCore pid=591) INFO 09-04 21:42:24 [qwen_triton_warmup.py:270] Warming up Qwen Triton kernels for model_type=qwen3_5_text.
  (EngineCore pid=591) 2026-09-04 21:42:25,103 - INFO - autotuner.py:829 - flashinfer.jit: [Autotuner]: Autotuning process starts ...
  (EngineCore pid=591) INFO 09-04 21:42:25 [kernel_warmup.py:256] Using FlashInfer autotune cache file: /tmp/.cache/vllm/flashinfer_autotune_cache/0.6.17/121a/5f70b0d01dae9826ff6e9cf7eff6e7aaec27995aaea5990a841c75c2bf697332/autotune_configs.json
  (EngineCore pid=591) 2026-09-04 21:42:45,792 - INFO - autotuner.py:852 - flashinfer.jit: [Autotuner]: Autotuning process ends
  (EngineCore pid=591) 2026-09-04 21:42:45,896 - INFO - autotuner.py:2269 - flashinfer.jit: [Autotuner]: Saved 32 configs to /tmp/.cache/vllm/flashinfer_autotune_cache/0.6.17/121a/5f70b0d01dae9826ff6e9cf7eff6e7aaec27995aaea5990a841c75c2bf697332/autotune_configs.json (32 new, 0 from previous config)

== torch.compile / cudagraph / memory profile / KV pool ==
  (EngineCore pid=591) INFO 09-04 21:40:23 [backends.py:1094] Using cache directory: /tmp/.cache/vllm/torch_compile_cache/5d60ce836d/rank_0_0/backbone for vLLM's torch.compile
  (EngineCore pid=591) INFO 09-04 21:41:19 [backends.py:393] Compiling a graph for compile range (1, 2048) takes 55.49 s
  (EngineCore pid=591) INFO 09-04 21:41:26 [decorators.py:708] saved AOT compiled function to /tmp/.cache/vllm/torch_compile_cache/torch_aot_compile/e86ef66b20cc4f9e96337658c52e4a63883838cd5ae90dc13a89e5bd6b0a5cfe/rank_0_0/model
  (EngineCore pid=591) INFO 09-04 21:41:26 [monitor.py:53] torch.compile took 75.25 s in total
  (EngineCore pid=591) INFO 09-04 21:42:07 [backends.py:1094] Using cache directory: /tmp/.cache/vllm/torch_compile_cache/5d60ce836d/rank_0_0/eagle_head for vLLM's torch.compile
  (EngineCore pid=591) INFO 09-04 21:42:14 [backends.py:393] Compiling a graph for compile range (1, 2048) takes 7.25 s
  (EngineCore pid=591) INFO 09-04 21:42:14 [decorators.py:708] saved AOT compiled function to /tmp/.cache/vllm/torch_compile_cache/torch_aot_compile/d7341365d869db6c78dbbde171cd5469a77920dda5a4694629d9e7d183dbf73f/rank_0_0/model
  (EngineCore pid=591) INFO 09-04 21:42:14 [monitor.py:53] torch.compile took 7.78 s in total
  (EngineCore pid=591) INFO 09-04 21:42:22 [gpu_worker.py:563] Available KV cache memory: 32.9 GiB
  (EngineCore pid=591) INFO 09-04 21:42:22 [kv_cache_utils.py:2235] GPU KV cache size: 741,961 tokens
  (EngineCore pid=591) INFO 09-04 21:42:22 [kv_cache_utils.py:2236] Maximum concurrency for 65,536 tokens per request: 11.32x
  (EngineCore pid=591) 
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):   0%|          | 0/11 [00:00<?, ?it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):   9%|▉         | 1/11 [00:00<00:01,  6.93it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  18%|█▊        | 2/11 [00:00<00:01,  7.14it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  27%|██▋       | 3/11 [00:00<00:01,  6.89it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  36%|███▋      | 4/11 [00:00<00:00,  7.04it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  45%|████▌     | 5/11 [00:00<00:00,  7.11it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  55%|█████▍    | 6/11 [00:00<00:00,  7.11it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  64%|██████▎   | 7/11 [00:00<00:00,  7.19it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  73%|███████▎  | 8/11 [00:01<00:00,  7.30it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  82%|████████▏ | 9/11 [00:01<00:00,  7.37it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE):  91%|█████████ | 10/11 [00:01<00:00,  7.33it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE): 100%|██████████| 11/11 [00:01<00:00,  7.19it/s]
Capturing CUDA graphs (mixed prefill-decode, PIECEWISE): 100%|██████████| 11/11 [00:01<00:00,  7.17it/s]
  (EngineCore pid=591) INFO 09-04 21:42:48 [gpu_model_runner.py:6913] Graph capturing finished in 3 secs, took 0.17 GiB
  (EngineCore pid=591) INFO 09-04 21:42:49 [core.py:348] init engine (profile, create kv cache, warmup model) took 166.26 s (compilation: 83.03 s)

== warnings and errors ==
  (APIServer pid=1) WARNING 09-04 21:36:43 [envs.py:2157] Unknown vLLM environment variable detected: VLLM_VERSION
  (APIServer pid=1) WARNING 09-04 21:36:43 [envs.py:2157] Unknown vLLM environment variable detected: VLLM_FLASH_ATTN_SRC_DIR
  (APIServer pid=1) WARNING 09-04 21:36:57 [registry.py:117] Model /hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f is treated as multimodal but has no registered multimodal processor; running in text-only mode.
  (APIServer pid=1) WARNING 09-04 21:36:57 [speculative.py:912] Enabling num_speculative_tokens > 1 will run multiple times of forward on same MTP layer,which may result in lower acceptance rate
  (APIServer pid=1) WARNING 09-04 21:36:57 [config.py:618] Mamba cache mode is set to 'align' for Qwen3_5ForConditionalGeneration by default when prefix caching is enabled
  (APIServer pid=1) WARNING 09-04 21:36:57 [vllm.py:1757] max_num_scheduled_tokens is set to 2048 based on the speculative decoding settings. This may lead to suboptimal performance. Consider increasing max_num_batched_tokens to accommodate the additional draft token slots, or decrease num_speculative_tokens or max_num_seqs.
  (EngineCore pid=591) WARNING 09-04 21:37:15 [__init__.py:205] min_p and logit_bias parameters won't work with speculative decoding.
  (EngineCore pid=591) WARNING 09-04 21:39:37 [vllm.py:1757] max_num_scheduled_tokens is set to 2048 based on the speculative decoding settings. This may lead to suboptimal performance. Consider increasing max_num_batched_tokens to accommodate the additional draft token slots, or decrease num_speculative_tokens or max_num_seqs.
  (EngineCore pid=591) WARNING 09-04 21:42:20 [kv_cache_utils.py:1261] Add 3 padding layers, may waste at most 6.25% KV cache memory
  (EngineCore pid=591) WARNING 09-04 21:42:20 [compilation.py:1458] CUDAGraphMode.FULL_AND_PIECEWISE is not supported with spec-decode for attention backend FlashInferBackend (support: AttentionCGSupport.UNIFORM_SINGLE_TOKEN_DECODE); setting cudagraph_mode=PIECEWISE
  (EngineCore pid=591) WARNING 09-04 21:42:22 [kv_cache_utils.py:1261] Add 3 padding layers, may waste at most 6.25% KV cache memory
  (APIServer pid=1) WARNING 09-04 21:43:04 [model.py:1637] Default vLLM sampling parameters have been overridden by the model's `generation_config.json`: `{'temperature': 1.0, 'top_k': 20, 'top_p': 0.95}`. If this is not intended, please relaunch vLLM instance with `--generation-config vllm`.
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.011 s
finished: 2026-09-04T21:43:30+00:00
```

```
## 2m: box state with the container serving
$ 
echo "--- free -h ---"; free -h
echo; echo "--- docker ps ---"; sg docker -c "docker ps --no-trunc --format \"{{.ID}}  {{.Names}}  {{.Status}}\""
echo; echo "--- docker stats (one shot) ---"; sg docker -c "docker stats --no-stream --format \"{{.Name}}  cpu={{.CPUPerc}}  mem={{.MemUsage}} ({{.MemPerc}})  pids={{.PIDs}}\""
echo; echo "--- host-side processes of the container ---"; ps -eo pid=,args= | grep "[v]llm serve" | cut -c1-140
echo; echo "--- port 8000 ---"; ss -ltnp 2>/dev/null | grep 8000
echo; echo "--- nvidia-smi ---"; nvidia-smi --query-gpu=power.draw,temperature.gpu,clocks.sm,utilization.gpu --format=csv,noheader
echo; echo "--- uptime ---"; uptime
echo; echo "--- /v1/models ---"; curl -s http://127.0.0.1:8000/v1/models
started: 2026-09-04T21:43:30+00:00
------------------------------------------------------------------------------
--- free -h ---
               total        used        free      shared  buff/cache   available
Mem:           121Gi        70Gi       4.6Gi       612Mi        48Gi        51Gi
Swap:           15Gi       1.6Gi        14Gi

--- docker ps ---
7698fee5e6081b19f3defd4a2a0b89c111aa98e8088565e88c2d63700953b349  vllm-a-step7  Up 6 minutes

--- docker stats (one shot) ---
vllm-a-step7  cpu=1.45%  mem=5.947GiB / 121.6GiB (4.89%)  pids=232

--- host-side processes of the container ---
1170100 docker run --rm --name vllm-a-step7 --device nvidia.com/gpu=all --network host --ipc=host --user 1000:1000 -e HOME=/tmp -e HF_HOME=/
1170207 /usr/bin/python /usr/local/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 --served-model-name tier-a --revisi

--- port 8000 ---
LISTEN 0      2048                                  127.0.0.1:8000       0.0.0.0:*    users:(("vllm",pid=1170207,fd=23))           

--- nvidia-smi ---
12.78 W, 51, 2411 MHz, 4 %

--- uptime ---
 21:43:31 up 16:12,  3 users,  load average: 2.96, 4.69, 4.77

--- /v1/models ---
{"object":"list","data":[{"id":"tier-a","object":"model","created":1788558211,"owned_by":"vllm","root":"unsloth/Qwen3.8-27B-NVFP4","parent":null,"max_model_len":65536,"permission":[{"id":"modelperm-bdf77f040b30e47f","object":"model_permission","created":1788558211,"allow_create_engine":false,"allow_sampling":true,"allow_logprobs":true,"allow_search_indices":false,"allow_view":true,"allow_fine_tuning":false,"organization":"*","group":null,"is_blocking":false}]}]}------------------------------------------------------------------------------
exit status: 0
elapsed: 1.129 s
finished: 2026-09-04T21:43:31+00:00
```

---

# Step 3: warm it, run the frozen battery, compare with the native rows

The battery is invoked exactly as `bench/02/battery/RUNS.md` invokes it for every
native row, with `LABEL=docker-mtp3`. The endpoint address is unchanged
(`http://127.0.0.1:8000`) because the container is on `--network host`, so the
instrument cannot tell the two runtimes apart.

```
## 3a: warm-up (bench/01/warmup.py)
$ 
cd /home/ryan/Repos/Hexapod
VLLM_BASE=http://127.0.0.1:8000 SERVED=tier-a /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
started: 2026-09-04T21:43:53+00:00
------------------------------------------------------------------------------
warmup interactive16k status=200  10.61s prompt_tokens=15352 completion_tokens=32
warmup small        status=200   0.54s prompt_tokens=18 completion_tokens=8
warmup scene_image  status=200   1.98s prompt_tokens=1041 completion_tokens=24
------------------------------------------------------------------------------
exit status: 0
elapsed: 13.264 s
finished: 2026-09-04T21:44:06+00:00
```

```
## 3b: snapshot, pre
$ bash $SCRATCH/snapd.sh docker-mtp3 pre
started: 2026-09-04T21:44:26+00:00
------------------------------------------------------------------------------
=== docker-mtp3 / pre ===
when      : 2026-09-04T21:44:26+00:00
uptime    :  21:44:26 up 16:13,  3 users,  load average: 2.64, 4.36, 4.66
loadavg   : 2.64 4.36 4.66 2/2004 1173097
runtime   : docker, nvcr.io/nvidia/vllm:26.08-py3, vLLM 0.27.1+93523f72.dev
container : 7698fee5e608 vllm-a-step7 Up 7 minutes
docker run pid: 1170100
tier-a up : Fri Sep 4 21:36:36 2026 / elapsed 07:49
free -h   :
                 total        used        free      shared  buff/cache   available
  Mem:           121Gi        71Gi       3.8Gi       637Mi        48Gi        50Gi
  Swap:           15Gi       1.6Gi        14Gi
top cpu   :
  %CPU     PID COMMAND
   329   42271 gnome-shell
  79.3 1170894 VLLM::EngineCor
   9.6   42621 gnome-remote-de
   7.5 1170207 vllm
   5.9   43558 firefox
gpu       : 13.00 W, 51, 2411 MHz, 2 %
--- /metrics (tier-a) ---
  vllm:spec_decode_num_drafts_total{engine="0",model_name="tier-a"} 22.0
  vllm:spec_decode_num_draft_tokens_total{engine="0",model_name="tier-a"} 66.0
  vllm:spec_decode_num_accepted_tokens_total{engine="0",model_name="tier-a"} 40.0
  vllm:spec_decode_num_accepted_tokens_per_pos_total{engine="0",model_name="tier-a",position="0"} 18.0
  vllm:spec_decode_num_accepted_tokens_per_pos_total{engine="0",model_name="tier-a",position="1"} 13.0
  vllm:spec_decode_num_accepted_tokens_per_pos_total{engine="0",model_name="tier-a",position="2"} 9.0
  vllm:num_requests_running{engine="0",model_name="tier-a"} 0.0
  vllm:prefix_cache_queries_total{engine="0",model_name="tier-a"} 16411.0
  vllm:prefix_cache_hits_total{engine="0",model_name="tier-a"} 0.0
  vllm:prompt_tokens_total{engine="0",model_name="tier-a"} 16411.0
  vllm:generation_tokens_total{engine="0",model_name="tier-a"} 64.0
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.108 s
finished: 2026-09-04T21:44:26+00:00
```

```
## 3c: the battery, LABEL=docker-mtp3
$ 
echo "START $(date -Is)"
cd /home/ryan/Repos/Hexapod/bench/02/battery && \
  BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY= LABEL=docker-mtp3 \
  ./bench-matrix.sh 2>&1 | tee bench-matrix-docker-mtp3.txt
echo "END   $(date -Is)"
started: 2026-09-04T21:44:31+00:00
------------------------------------------------------------------------------
START 2026-09-04T21:44:31+00:00
Workload matrix v1, endpoint http://127.0.0.1:8000 (model id: tier-a)
greedy, fresh single-turn prompts, decode net of prefill (two-call delta)

  math (EN, eval-style)   :  25.4 tok/s
  code (EN)               :  21.5 tok/s
  code (DE)               :  23.0 tok/s
  technical explain (FR)  :  20.7 tok/s
  reasoning (FR)          :  22.8 tok/s
  free prose (EN)         :  15.8 tok/s
  free prose (FR)         :  15.7 tok/s
  free prose (DE)         :  16.0 tok/s

written: bench-matrix-docker-mtp3.json   (post it: results are comparable across engines/boxes)
END   2026-09-04T21:49:23+00:00
------------------------------------------------------------------------------
exit status: 0
elapsed: 291.740 s
finished: 2026-09-04T21:49:23+00:00
```

```
## 3d: snapshot, post
$ bash $SCRATCH/snapd.sh docker-mtp3 post
started: 2026-09-04T21:49:33+00:00
------------------------------------------------------------------------------
=== docker-mtp3 / post ===
when      : 2026-09-04T21:49:33+00:00
uptime    :  21:49:33 up 16:18,  3 users,  load average: 4.58, 4.13, 4.42
loadavg   : 4.58 4.13 4.42 2/1998 1173861
runtime   : docker, nvcr.io/nvidia/vllm:26.08-py3, vLLM 0.27.1+93523f72.dev
container : 7698fee5e608 vllm-a-step7 Up 12 minutes
docker run pid: 1170100
tier-a up : Fri Sep 4 21:36:36 2026 / elapsed 12:56
free -h   :
                 total        used        free      shared  buff/cache   available
  Mem:           121Gi        71Gi       3.9Gi       641Mi        48Gi        50Gi
  Swap:           15Gi       1.6Gi        14Gi
top cpu   :
  %CPU     PID COMMAND
   329   42271 gnome-shell
  86.6 1170894 VLLM::EngineCor
   9.6   42621 gnome-remote-de
   5.9   43558 firefox
   4.8 1170207 vllm
gpu       : 14.24 W, 57, 2405 MHz, 3 %
--- /metrics (tier-a) ---
  vllm:spec_decode_num_drafts_total{engine="0",model_name="tier-a"} 2167.0
  vllm:spec_decode_num_draft_tokens_total{engine="0",model_name="tier-a"} 6501.0
  vllm:spec_decode_num_accepted_tokens_total{engine="0",model_name="tier-a"} 3594.0
  vllm:spec_decode_num_accepted_tokens_per_pos_total{engine="0",model_name="tier-a",position="0"} 1644.0
  vllm:spec_decode_num_accepted_tokens_per_pos_total{engine="0",model_name="tier-a",position="1"} 1137.0
  vllm:spec_decode_num_accepted_tokens_per_pos_total{engine="0",model_name="tier-a",position="2"} 813.0
  vllm:num_requests_running{engine="0",model_name="tier-a"} 0.0
  vllm:prefix_cache_queries_total{engine="0",model_name="tier-a"} 17900.0
  vllm:prefix_cache_hits_total{engine="0",model_name="tier-a"} 0.0
  vllm:prompt_tokens_total{engine="0",model_name="tier-a"} 17900.0
  vllm:generation_tokens_total{engine="0",model_name="tier-a"} 5765.0
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.119 s
finished: 2026-09-04T21:49:33+00:00
```

```
## 3e: fold the run into a row with the same analyzer Part E used (bench/02/battery/analyze.py)
$ 
cd /home/ryan/Repos/Hexapod/bench/02/battery && /usr/bin/python3 ./analyze.py docker-mtp3 mtp3 mtp3b
started: 2026-09-04T21:49:38+00:00
------------------------------------------------------------------------------

===== docker-mtp3 =====
  window   : 2026-09-04T21:44:26+00:00 -> 2026-09-04T21:49:33+00:00
  tier-a   : pid None, Fri Sep 4 21:36:36 2026 / elapsed 07:49
  loadavg  : pre 2.64 4.36 4.66 2/2004 1173097 | post 4.58 4.13 4.42 2/1998 1173861
          math (EN, eval-style)     25.4
    CODE  code (EN)                 21.5
    CODE  code (DE)                 23.0
          technical explain (FR)    20.7
          reasoning (FR)            22.8
    PROSE free prose (EN)           15.8
    PROSE free prose (FR)           15.7
    PROSE free prose (DE)           16.0
  prose mean 15.83   code mean 22.25   overall 20.11   overall-excl-math 19.36
  drafts 2145  draft_tok 6435  accepted 3554  acceptance 0.55
  accepted/draft 1.66  -> tokens per target forward 2.66
    pos0: 1626/2145 = 0.76
    pos1: 1124/2145 = 0.52
    pos2: 804/2145 = 0.37
  prefix cache 0/1489 = 0.00   gen_tok 5701  prompt_tok 1489

===== mtp3 =====
  window   : 2026-09-04T19:55:15+00:00 -> 2026-09-04T20:00:15+00:00
  tier-a   : pid 604376, Fri Sep 4 17:12:46 2026 / elapsed 02:42:28
  loadavg  : pre 3.42 4.91 5.18 21/2133 1067796 | post 4.19 4.02 4.66 22/2132 1068774
          math (EN, eval-style)    
    CODE  code (EN)                 22.9
    CODE  code (DE)                 20.0
          technical explain (FR)    19.0
          reasoning (FR)            25.2
    PROSE free prose (EN)           17.1
    PROSE free prose (FR)           17.0
    PROSE free prose (DE)           16.2
  prose mean 16.77   code mean 21.45   overall 19.63   overall-excl-math 19.63
  drafts 2115  draft_tok 6345  accepted 3445  acceptance 0.54
  accepted/draft 1.63  -> tokens per target forward 2.63
    pos0: 1565/2115 = 0.74
    pos1: 1104/2115 = 0.52
    pos2: 776/2115 = 0.37
  prefix cache 0/1489 = 0.00   gen_tok 5554  prompt_tok 1489

===== mtp3b =====
  window   : 2026-09-04T21:08:20+00:00 -> 2026-09-04T21:13:05+00:00
  tier-a   : pid 1123637, Fri Sep 4 21:02:24 2026 / elapsed 05:56
  loadavg  : pre 4.06 5.44 5.76 21/2127 1126118 | post 3.39 3.82 4.95 3/2129 1126830
          math (EN, eval-style)     27.4
    CODE  code (EN)                 22.9
    CODE  code (DE)                 21.5
          technical explain (FR)    17.8
          reasoning (FR)            25.0
    PROSE free prose (EN)           17.3
    PROSE free prose (FR)           16.2
    PROSE free prose (DE)           15.9
  prose mean 16.47   code mean 22.20   overall 20.50   overall-excl-math 19.51
  drafts 2113  draft_tok 6339  accepted 3480  acceptance 0.55
  accepted/draft 1.65  -> tokens per target forward 2.65
    pos0: 1591/2113 = 0.75
    pos1: 1095/2113 = 0.52
    pos2: 794/2113 = 0.38
  prefix cache 0/1489 = 0.00   gen_tok 5590  prompt_tok 1489

| config | math (EN, eval-style) | code (EN) | code (DE) | technical explain (FR) | reasoning (FR) | free prose (EN) | free prose (FR) | free prose (DE) | prose | code | overall | overall7 | acceptance | tok/forward |
| docker-mtp3 | 25.4 | 21.5 | 23.0 | 20.7 | 22.8 | 15.8 | 15.7 | 16.0 | 15.83 | 22.25 | 20.11 | 19.36 | 0.55 | 2.66 |
| mtp3 |  | 22.9 | 20.0 | 19.0 | 25.2 | 17.1 | 17.0 | 16.2 | 16.77 | 21.45 | 19.63 | 19.63 | 0.54 | 2.63 |
| mtp3b | 27.4 | 22.9 | 21.5 | 17.8 | 25.0 | 17.3 | 16.2 | 15.9 | 16.47 | 22.20 | 20.50 | 19.51 | 0.55 | 2.65 |
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.027 s
finished: 2026-09-04T21:49:38+00:00
```

### 3f: the battery repeated on the same container, `docker-mtp3b`

Part E's method: never trust a single row. The same-server repeat is what fixed
the native noise floor at ±0.13 tok/s on the prose mean (`RUNS.md`, runs 5/5b and
2/6), and the container row's prose mean came out 0.6–0.9 below both native n=3
rows — far enough outside that floor to be worth a second look before it is
called a result. No restart, no configuration change; only the clock differs.

```
## 3f: the battery again, same container, LABEL=docker-mtp3b
$ 
bash $SCRATCH/snapd.sh docker-mtp3b pre >/dev/null
echo "START $(date -Is)"
cd /home/ryan/Repos/Hexapod/bench/02/battery && \
  BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY= LABEL=docker-mtp3b \
  ./bench-matrix.sh 2>&1 | tee bench-matrix-docker-mtp3b.txt
echo "END   $(date -Is)"
bash $SCRATCH/snapd.sh docker-mtp3b post >/dev/null
echo
grep -E "^loadavg" /home/ryan/Repos/Hexapod/bench/02/battery/snap-docker-mtp3b-{pre,post}.txt
started: 2026-09-04T21:50:05+00:00
------------------------------------------------------------------------------
START 2026-09-04T21:50:05+00:00
Workload matrix v1, endpoint http://127.0.0.1:8000 (model id: tier-a)
greedy, fresh single-turn prompts, decode net of prefill (two-call delta)

  math (EN, eval-style)   :  25.5 tok/s
  code (EN)               :  21.6 tok/s
  code (DE)               :  23.2 tok/s
  technical explain (FR)  :  20.7 tok/s
  reasoning (FR)          :  22.8 tok/s
  free prose (EN)         :  15.8 tok/s
  free prose (FR)         :  15.7 tok/s
  free prose (DE)         :  15.9 tok/s

written: bench-matrix-docker-mtp3b.json   (post it: results are comparable across engines/boxes)
END   2026-09-04T21:54:57+00:00

/home/ryan/Repos/Hexapod/bench/02/battery/snap-docker-mtp3b-pre.txt:loadavg   : 4.15 4.14 4.42 21/1996 1174008
/home/ryan/Repos/Hexapod/bench/02/battery/snap-docker-mtp3b-post.txt:loadavg   : 6.75 5.74 5.04 2/1993 1174690
------------------------------------------------------------------------------
exit status: 0
elapsed: 291.742 s
finished: 2026-09-04T21:54:57+00:00
```

```
## 3g: the four comparable rows, folded by analyze.py
$ 
cd /home/ryan/Repos/Hexapod/bench/02/battery && /usr/bin/python3 ./analyze.py docker-mtp3 docker-mtp3b mtp3 mtp3b 2>&1 | tail -12
started: 2026-09-04T21:55:04+00:00
------------------------------------------------------------------------------
  drafts 2113  draft_tok 6339  accepted 3480  acceptance 0.55
  accepted/draft 1.65  -> tokens per target forward 2.65
    pos0: 1591/2113 = 0.75
    pos1: 1095/2113 = 0.52
    pos2: 794/2113 = 0.38
  prefix cache 0/1489 = 0.00   gen_tok 5590  prompt_tok 1489

| config | math (EN, eval-style) | code (EN) | code (DE) | technical explain (FR) | reasoning (FR) | free prose (EN) | free prose (FR) | free prose (DE) | prose | code | overall | overall7 | acceptance | tok/forward |
| docker-mtp3 | 25.4 | 21.5 | 23.0 | 20.7 | 22.8 | 15.8 | 15.7 | 16.0 | 15.83 | 22.25 | 20.11 | 19.36 | 0.55 | 2.66 |
| docker-mtp3b | 25.5 | 21.6 | 23.2 | 20.7 | 22.8 | 15.8 | 15.7 | 15.9 | 15.80 | 22.40 | 20.15 | 19.39 | 0.55 | 2.66 |
| mtp3 |  | 22.9 | 20.0 | 19.0 | 25.2 | 17.1 | 17.0 | 16.2 | 16.77 | 21.45 | 19.63 | 19.63 | 0.54 | 2.63 |
| mtp3b | 27.4 | 22.9 | 21.5 | 17.8 | 25.0 | 17.3 | 16.2 | 15.9 | 16.47 | 22.20 | 20.50 | 19.51 | 0.55 | 2.65 |
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.029 s
finished: 2026-09-04T21:55:04+00:00
```

```
## 3h: engine-level differences, container 0.27.1 vs native 0.28.0, from the two start-up logs
$ 
echo "=== KV pool / available KV memory ==="
echo "-- container (bench/02/logs/vllm-a-docker.log, 0.27.1, MTP n=3, gmu 0.50) --"
grep -hE "Available KV cache memory|GPU KV cache size|Maximum concurrency|Add [0-9]+ padding layers" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | tail -4 | sed "s/^/  /"
echo "-- native mtp3b (bench/02/logs/vllm-a-mtp3b.log, 0.28.0, MTP n=3, gmu 0.50) --"
grep -hE "Available KV cache memory|GPU KV cache size|Maximum concurrency|Add [0-9]+ padding layers" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-mtp3b.log | tail -4 | sed "s/^/  /"
echo
echo "=== attention backend / NVFP4 kernel / DeepGEMM ==="
echo "-- container --"
grep -hE "Using .*attention backend|NVFP4 GEMM|deep_gemm|DeepGEMM|resolved query dtypes|Selected Cutlass" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /"
echo "-- native mtp3b --"
grep -hE "Using .*attention backend|NVFP4 GEMM|deep_gemm|DeepGEMM|resolved query dtypes|Selected Cutlass" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-mtp3b.log | sed "s/^/  /"
echo
echo "=== multimodal ==="
echo "-- container --"
grep -hiE "multimodal|limit_mm|mm_prefix" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /" | head -6
echo "-- native mtp3b --"
grep -hiE "multimodal|limit_mm|mm_prefix" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-mtp3b.log | sed "s/^/  /" | head -6
echo
echo "=== cudagraph mode ==="
echo "-- container --"; grep -hE "cudagraph_mode=|Graph capturing finished" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log | sed "s/^/  /"
echo "-- native mtp3b --"; grep -hE "cudagraph_mode=|Graph capturing finished" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-mtp3b.log | sed "s/^/  /"
echo
echo "=== attention block size (the mamba/prefix-cache interaction) ==="
grep -h "attention block size" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-mtp3b.log | sed "s/^/  /"
echo
echo "=== init engine time ==="
grep -h "init engine" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-docker.log /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-mtp3b.log | sed "s/^/  /"
started: 2026-09-04T21:55:27+00:00
------------------------------------------------------------------------------
=== KV pool / available KV memory ===
-- container (bench/02/logs/vllm-a-docker.log, 0.27.1, MTP n=3, gmu 0.50) --
  (EngineCore pid=591) INFO 09-04 21:42:22 [gpu_worker.py:563] Available KV cache memory: 32.9 GiB
  (EngineCore pid=591) WARNING 09-04 21:42:22 [kv_cache_utils.py:1261] Add 3 padding layers, may waste at most 6.25% KV cache memory
  (EngineCore pid=591) INFO 09-04 21:42:22 [kv_cache_utils.py:2235] GPU KV cache size: 741,961 tokens
  (EngineCore pid=591) INFO 09-04 21:42:22 [kv_cache_utils.py:2236] Maximum concurrency for 65,536 tokens per request: 11.32x
-- native mtp3b (bench/02/logs/vllm-a-mtp3b.log, 0.28.0, MTP n=3, gmu 0.50) --
  (EngineCore pid=1123860) WARNING 09-04 21:07:05 [kv_cache_utils.py:1227] Add 3 padding layers, may waste at most 6.25% KV cache memory
  (EngineCore pid=1123860) INFO 09-04 21:07:08 [gpu_worker.py:578] Available KV cache memory: 32.56 GiB
  (EngineCore pid=1123860) WARNING 09-04 21:07:08 [kv_cache_utils.py:1227] Add 3 padding layers, may waste at most 6.25% KV cache memory
  (EngineCore pid=1123860) INFO 09-04 21:07:08 [kv_cache_utils.py:1869] GPU KV cache size: 733,769 tokens, Maximum concurrency for 65,536 tokens per request: 11.20x

=== attention backend / NVFP4 kernel / DeepGEMM ===
-- container --
  (EngineCore pid=591) INFO 09-04 21:37:20 [__init__.py:665] Selected CutlassFP8ScaledMMLinearKernel for CompressedTensorsW8A8Fp8
  (EngineCore pid=591) INFO 09-04 21:37:20 [deep_gemm.py:175] deep_gemm not found in site-packages, trying vendored vllm.third_party.deep_gemm
  (EngineCore pid=591) INFO 09-04 21:37:20 [deep_gemm.py:202] DeepGEMM PDL enabled on vllm.third_party.deep_gemm.
  (EngineCore pid=591) INFO 09-04 21:37:20 [deep_gemm.py:120] DeepGEMM E8M0 enabled on current platform.
  (EngineCore pid=591) INFO 09-04 21:37:20 [__init__.py:1077] Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM
  (EngineCore pid=591) INFO 09-04 21:37:21 [cuda.py:482] Using FLASHINFER attention backend out of potential backends: ['FLASHINFER', 'TRITON_ATTN'].
  (EngineCore pid=591) INFO 09-04 21:42:20 [flashinfer.py:824] FlashInfer resolved query dtypes: prefill=torch.bfloat16, decode=torch.bfloat16, decode_backend=flashinfer-native, kv_cache_dtype=torch.float8_e4m3fn, arch=sm121
-- native mtp3b --
  (EngineCore pid=1123860) INFO 09-04 21:02:54 [__init__.py:720] Selected CutlassFP8ScaledMMLinearKernel for CompressedTensorsW8A8Fp8
  (EngineCore pid=1123860) INFO 09-04 21:02:54 [deep_gemm.py:186] deep_gemm not found in site-packages, trying vendored vllm.third_party.deep_gemm
  (EngineCore pid=1123860) INFO 09-04 21:02:54 [deep_gemm.py:213] DeepGEMM PDL enabled on vllm.third_party.deep_gemm.
  (EngineCore pid=1123860) INFO 09-04 21:02:54 [deep_gemm.py:131] DeepGEMM E8M0 enabled on current platform.
  (EngineCore pid=1123860) INFO 09-04 21:02:54 [__init__.py:1100] Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM
  (EngineCore pid=1123860) INFO 09-04 21:02:54 [cuda.py:486] Using FLASHINFER attention backend out of potential backends: ['FLASHINFER', 'TRITON_ATTN'].
  (EngineCore pid=1123860) INFO 09-04 21:07:05 [flashinfer.py:907] FlashInfer resolved query dtypes: prefill=torch.bfloat16, decode=torch.bfloat16, decode_backend=xqa, kv_cache_dtype=torch.float8_e4m3fn, arch=sm121

=== multimodal ===
-- container --
  (APIServer pid=1) INFO 09-04 21:36:43 [api_utils.py:273] non-default args: {'model_tag': 'unsloth/Qwen3.8-27B-NVFP4', 'enable_auto_tool_choice': True, 'tool_call_parser': 'qwen3_coder', 'enable_prompt_tokens_details': True, 'host': '127.0.0.1', 'model': 'unsloth/Qwen3.8-27B-NVFP4', 'revision': '57926baca9a82b4d6906b43f2750d55315f5b10f', 'max_model_len': 65536, 'served_model_name': ['tier-a'], 'reasoning_parser': 'qwen3', 'gpu_memory_utilization': 0.5, 'kv_cache_dtype': 'fp8', 'enable_prefix_caching': True, 'limit_mm_per_prompt': {'image': 4}, 'max_num_seqs': 8, 'scheduling_policy': 'priority', 'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 3}}
  (APIServer pid=1) WARNING 09-04 21:36:57 [registry.py:117] Model /hf/hub/models--unsloth--Qwen3.8-27B-NVFP4/snapshots/57926baca9a82b4d6906b43f2750d55315f5b10f is treated as multimodal but has no registered multimodal processor; running in text-only mode.
  (APIServer pid=1) INFO 09-04 21:36:57 [model.py:842] Disabled mm_prefix attention mode because multimodal inputs are configuration-disabled. Attention backends without mm_prefix support may now be selected.
-- native mtp3b --
  (APIServer pid=1123637) INFO 09-04 21:02:28 [api_utils.py:272] non-default args: {'model_tag': 'unsloth/Qwen3.8-27B-NVFP4', 'enable_auto_tool_choice': True, 'tool_call_parser': 'qwen3_coder', 'enable_prompt_tokens_details': True, 'host': '127.0.0.1', 'model': 'unsloth/Qwen3.8-27B-NVFP4', 'revision': '57926baca9a82b4d6906b43f2750d55315f5b10f', 'max_model_len': 65536, 'served_model_name': ['tier-a'], 'reasoning_parser': 'qwen3', 'gpu_memory_utilization': 0.5, 'kv_cache_dtype': 'fp8', 'enable_prefix_caching': True, 'limit_mm_per_prompt': {'image': 4}, 'max_num_seqs': 8, 'scheduling_policy': 'priority', 'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 3}}
  (APIServer pid=1123637) INFO 09-04 21:02:31 [model.py:875] Disabled mm_prefix attention mode because multimodal inputs are configuration-disabled. Attention backends without mm_prefix support may now be selected.

=== cudagraph mode ===
-- container --
  (EngineCore pid=591) WARNING 09-04 21:42:20 [compilation.py:1458] CUDAGraphMode.FULL_AND_PIECEWISE is not supported with spec-decode for attention backend FlashInferBackend (support: AttentionCGSupport.UNIFORM_SINGLE_TOKEN_DECODE); setting cudagraph_mode=PIECEWISE
  (EngineCore pid=591) INFO 09-04 21:42:48 [gpu_model_runner.py:6913] Graph capturing finished in 3 secs, took 0.17 GiB
-- native mtp3b --
  (EngineCore pid=1123860) INFO 09-04 21:07:36 [gpu_model_runner.py:7048] Graph capturing finished in 3 secs, took 0.25 GiB

=== attention block size (the mamba/prefix-cache interaction) ===
  (EngineCore pid=591) INFO 09-04 21:40:03 [interface.py:911] Setting attention block size to 1600 tokens to ensure that attention page size is >= mamba page size.
  (EngineCore pid=1123860) INFO 09-04 21:05:33 [interface.py:911] Setting attention block size to 1600 tokens to ensure that attention page size is >= mamba page size.

=== init engine time ===
  (EngineCore pid=591) INFO 09-04 21:42:49 [core.py:348] init engine (profile, create kv cache, warmup model) took 166.26 s (compilation: 83.03 s)
  (EngineCore pid=1123860) INFO 09-04 21:07:37 [core.py:347] init engine (profile, create kv cache, warmup model) took 123.98 s (compilation: 47.71 s)
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.036 s
finished: 2026-09-04T21:55:27+00:00
```

```
## 3i: the multimodal warning is cosmetic — warmup.py's image turn is identical on both engines
$ 
echo "container 0.27.1 :"; grep scene_image /home/ryan/Repos/Hexapod/bench/02/docker/cross-check.md | head -1 | sed "s/^/  /"
echo "native 0.28.0    :"; grep -h scene_image /home/ryan/Repos/Hexapod/bench/02/battery/restart-mtp3b.txt | sed "s/^/  /"
echo
echo "Same status, same prompt_tokens (1041), same completion_tokens (24). 0.27.1"
echo "additionally logs \"treated as multimodal but has no registered multimodal"
echo "processor; running in text-only mode\", which 0.28.0 does not print; both engines"
echo "log \"Disabled mm_prefix attention mode because multimodal inputs are"
echo "configuration-disabled\". As far as this instrument can see the image path"
echo "behaves the same on both."
started: 2026-09-04T21:56:00+00:00
------------------------------------------------------------------------------
container 0.27.1 :
  warmup scene_image  status=200   1.98s prompt_tokens=1041 completion_tokens=24
native 0.28.0    :
  warmup scene_image  status=200   1.66s prompt_tokens=1041 completion_tokens=24

Same status, same prompt_tokens (1041), same completion_tokens (24). 0.27.1
additionally logs "treated as multimodal but has no registered multimodal
processor; running in text-only mode", which 0.28.0 does not print; both engines
log "Disabled mm_prefix attention mode because multimodal inputs are
configuration-disabled". As far as this instrument can see the image path
behaves the same on both.
------------------------------------------------------------------------------
exit status: 0
elapsed: 0.005 s
finished: 2026-09-04T21:56:00+00:00
```

---

# Step 4: stop the container, restore the native servers

```
## 4a: stop the container
$ 
echo "[$(date -Is)] docker stop vllm-a-step7"
time sg docker -c "docker stop vllm-a-step7"
for i in $(seq 1 60); do sg docker -c "docker ps -aq -f name=vllm-a-step7" | grep -q . || break; sleep 1; done
echo
echo "--- docker ps -a (must be empty of vllm-a-step7; --rm removes it) ---"
sg docker -c "docker ps -a"
echo
echo "--- host-side docker run wrapper gone? ---"
ps -eo pid=,args= | grep "[v]llm serve" | cut -c1-120 || echo "  (no vllm serve process)"
ps -p 1170100 >/dev/null 2>&1 && echo "  wrapper pid 1170100 STILL ALIVE" || echo "  wrapper pid 1170100 gone"
echo
echo "--- port 8000 ---"
for i in $(seq 1 60); do ss -ltn | grep -q "127.0.0.1:8000" || break; sleep 1; done
ss -ltn | grep -q "127.0.0.1:8000" && echo "  port 8000 STILL BOUND" || echo "  port 8000 free"
echo
echo "--- images kept (the pulled image STAYS, per the task rules) ---"
sg docker -c "docker images"
echo
echo "--- free -h ---"; free -h
started: 2026-09-04T21:56:00+00:00
------------------------------------------------------------------------------
[2026-09-04T21:56:00+00:00] docker stop vllm-a-step7
vllm-a-step7

real	0m1.917s
user	0m0.002s
sys	0m0.013s

--- docker ps -a (must be empty of vllm-a-step7; --rm removes it) ---
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES

--- host-side docker run wrapper gone? ---
1174977 /bin/bash -c <interactive shell init>
1174994 bash $SCRATCH/rec.sh 4a: stop the container  
1174997 bash -c  echo "[$(date -Is)] docker stop vllm-a-step7" time sg docker -c "docker stop vllm-a-step7" for i in $(s
  wrapper pid 1170100 gone

--- port 8000 ---
  port 8000 free

--- images kept (the pulled image STAYS, per the task rules) ---
WARNING: This output is designed for human readability. For machine-readable output, please use --format.
IMAGE                                         ID             DISK USAGE   CONTENT SIZE   EXTRA
nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04   bd59924159b3        415MB             0B        
nvcr.io/nvidia/vllm:26.08-py3                 20b5b6d2f470       25.5GB             0B        

--- free -h ---
               total        used        free      shared  buff/cache   available
Mem:           121Gi       7.8Gi        67Gi       531Mi        48Gi       113Gi
Swap:           15Gi       1.6Gi        14Gi
------------------------------------------------------------------------------
exit status: 0
elapsed: 3.028 s
finished: 2026-09-04T21:56:03+00:00
```

```
## 4b: restart Tier A natively, STEP=8 (the Part E winner: DFlash2 n=7), gmu 0.50
$ 
cd /home/ryan/Repos/Hexapod
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
T0=$(date +%s); echo "[$(date -Is)] launching"
GPU_MEM_UTIL=0.50 STEP=8 DETACH=1 LOG=/home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-restored.log bench/01/vllm/serve.sh
for i in $(seq 1 900); do
  [ "$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/health 2>/dev/null)" = 200 ] && break
  sleep 1
done
T1=$(date +%s)
C=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/health)
echo "[$(date -Is)] /health $C, time to ready $((T1-T0)) s"
APID=$(ps -eo pid=,args= | awk "\$2 ~ /^\/home\/ryan\/venvs\/vllm\/bin\/python\$/ && \$0 ~ /unsloth\/Qwen3.8-27B-NVFP4/ {print \$1; exit}")
echo "[$(date -Is)] tier-a pid=$APID"
grep -hE "GPU KV cache size|Maximum concurrency|Available KV cache|speculative_config" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-restored.log | tail -3 | cut -c1-400
free -h
started: 2026-09-04T21:56:21+00:00
------------------------------------------------------------------------------
[2026-09-04T21:56:21+00:00] launching
detached: pgid 1175190 -> /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-restored.log
[2026-09-04T22:00:16+00:00] /health 200, time to ready 235 s
[2026-09-04T22:00:16+00:00] tier-a pid=1175190
(EngineCore pid=1175411) INFO 09-04 21:56:41 [core.py:122] Initializing a V1 LLM engine (v0.28.0) with config: model='unsloth/Qwen3.8-27B-NVFP4', speculative_config=SpeculativeConfig(method='dflash', model='z-lab/Qwen3.8-27B-DFlash2', num_spec_tokens=7), tokenizer='unsloth/Qwen3.8-27B-NVFP4', skip_tokenizer_init=False, tokenizer_mode=auto, revision=57926baca9a82b4d6906b43f2750d55315f5b10f, tokeniz
(EngineCore pid=1175411) INFO 09-04 21:59:43 [gpu_worker.py:578] Available KV cache memory: 31.29 GiB
(EngineCore pid=1175411) INFO 09-04 21:59:43 [kv_cache_utils.py:1869] GPU KV cache size: 511,437 tokens, Maximum concurrency for 65,536 tokens per request: 7.80x
               total        used        free      shared  buff/cache   available
Mem:           121Gi        71Gi       1.6Gi       629Mi        49Gi        49Gi
Swap:           15Gi       1.6Gi        14Gi
------------------------------------------------------------------------------
exit status: 0
elapsed: 234.877 s
finished: 2026-09-04T22:00:16+00:00
```

```
## 4c: restart Tier B natively, its Part B final configuration (STEP=7, gmu 0.20)
$ 
cd /home/ryan/Repos/Hexapod
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
echo "--- tier-a is up first (sequential start; Part B recorded that a simultaneous start fails) ---"
echo -n "  :8000 /health -> "; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/health
T0=$(date +%s); echo "[$(date -Is)] launching tier-b"
GPU_MEM_UTIL=0.20 STEP=7 DETACH=1 LOG=/home/ryan/Repos/Hexapod/bench/02/logs/vllm-b-restored.log bench/02/vllm-b/serve.sh
for i in $(seq 1 900); do
  [ "$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8004/health 2>/dev/null)" = 200 ] && break
  sleep 1
done
T1=$(date +%s)
echo "[$(date -Is)] :8004 /health $(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8004/health), time to ready $((T1-T0)) s"
grep -hE "GPU KV cache size|Maximum concurrency" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-b-restored.log | tail -2 | cut -c1-250
echo
echo "--- APIServer pids as the two logs report them ---"
grep -ho "(APIServer pid=[0-9]*)" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-a-restored.log | tail -1
grep -ho "(APIServer pid=[0-9]*)" /home/ryan/Repos/Hexapod/bench/02/logs/vllm-b-restored.log | tail -1
started: 2026-09-04T22:00:36+00:00
------------------------------------------------------------------------------
--- tier-a is up first (sequential start; Part B recorded that a simultaneous start fails) ---
  :8000 /health -> 200
[2026-09-04T22:00:36+00:00] launching tier-b
detached: pgid 1176880 -> /home/ryan/Repos/Hexapod/bench/02/logs/vllm-b-restored.log
the real server PID is the '(APIServer pid=N)' line in that log; record it.
[2026-09-04T22:03:20+00:00] :8004 /health 200, time to ready 164 s
(EngineCore pid=1177096) INFO 09-04 22:02:58 [kv_cache_utils.py:1869] GPU KV cache size: 263,868 tokens, Maximum concurrency for 16,384 tokens per request: 16.11x

--- APIServer pids as the two logs report them ---
(APIServer pid=1175190)
(APIServer pid=1176880)
------------------------------------------------------------------------------
exit status: 0
elapsed: 164.398 s
finished: 2026-09-04T22:03:20+00:00
```

```
## 4d: warm both, confirm /health 200 on both, record the new PIDs
$ 
cd /home/ryan/Repos/Hexapod
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
echo "--- warm tier-a ---"
VLLM_BASE=http://127.0.0.1:8000 SERVED=tier-a /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
echo "--- warm tier-b ---"
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
echo
echo "--- /health ---"
for p in 8000 8004; do echo -n "  :$p -> "; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:$p/health; done
echo
echo "--- /v1/models ---"
curl -s http://127.0.0.1:8000/v1/models | /usr/bin/python3 -c "import json,sys; d=json.load(sys.stdin)[\"data\"][0]; print(\"  8000:\", d[\"id\"], d[\"root\"], \"max_model_len\", d[\"max_model_len\"])"
curl -s http://127.0.0.1:8004/v1/models | /usr/bin/python3 -c "import json,sys; d=json.load(sys.stdin)[\"data\"][0]; print(\"  8004:\", d[\"id\"], d[\"root\"], \"max_model_len\", d[\"max_model_len\"])"
echo
echo "--- the two servers, final ---"
ps -eo pid=,lstart=,etime=,args= | grep "[v]llm serve" | cut -c1-150
echo
echo "--- ports ---"; ss -ltnp 2>/dev/null | grep -E "127.0.0.1:(8000|8004)"
echo; echo "--- free -h ---"; free -h
echo; echo "--- nvidia-smi ---"; nvidia-smi --query-gpu=power.draw,temperature.gpu,clocks.sm,utilization.gpu --format=csv,noheader
echo; echo "--- uptime ---"; uptime
echo; echo "--- no container left ---"; sg docker -c "docker ps -a"
started: 2026-09-04T22:03:38+00:00
------------------------------------------------------------------------------
--- warm tier-a ---
warmup interactive16k status=200  12.18s prompt_tokens=15353 completion_tokens=32
warmup small        status=200   0.40s prompt_tokens=18 completion_tokens=8
warmup scene_image  status=200   1.04s prompt_tokens=1041 completion_tokens=24
--- warm tier-b ---
warmup interactive16k status=200   4.57s prompt_tokens=15353 completion_tokens=32
warmup small        status=200   0.44s prompt_tokens=18 completion_tokens=8
warmup scene_image  status=200   1.53s prompt_tokens=1041 completion_tokens=24

--- /health ---
  :8000 -> 200
  :8004 -> 200

--- /v1/models ---
  8000: tier-a unsloth/Qwen3.8-27B-NVFP4 max_model_len 65536
  8004: tier-b Qwen/Qwen3.5-4B max_model_len 16384

--- the two servers, final ---
1175190 Fri Sep  4 21:56:21 2026       07:37 /home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 12
1176880 Fri Sep  4 22:00:35 2026       03:22 /home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B --host 127.0.0.1 --

--- ports ---
LISTEN 0      2048                                  127.0.0.1:8004       0.0.0.0:*    users:(("vllm",pid=1176880,fd=43))           
LISTEN 0      2048                                  127.0.0.1:8000       0.0.0.0:*    users:(("vllm",pid=1175190,fd=43))           

--- free -h ---
               total        used        free      shared  buff/cache   available
Mem:           121Gi        97Gi       6.2Gi       698Mi        19Gi        24Gi
Swap:           15Gi       1.7Gi        14Gi

--- nvidia-smi ---
27.14 W, 55, 2405 MHz, 96 %

--- uptime ---
 22:03:58 up 16:33,  3 users,  load average: 5.20, 5.96, 5.58

--- no container left ---
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
------------------------------------------------------------------------------
exit status: 0
elapsed: 20.576 s
finished: 2026-09-04T22:03:58+00:00
```

---

# Summary of steps 2-4

## What is inside the image

| | native | container |
|---|---|---|
| vLLM | **0.28.0** | **0.27.1+93523f72.dev** (`VLLM_VERSION=0.27.1+93523f72`, `NVIDIA_VLLM_VERSION=26.08`) |
| torch | 2.13.0+cu130 | **2.14.0a0+4fdf77b940.nv26.08** |
| `torch.version.cuda` | 13.0 | **13.4** — runs on this box only through **CUDA forward compatibility** (`/usr/local/cuda/compat`, put on `LD_LIBRARY_PATH` by the image entrypoint) over the 580.173.02 / CUDA 13.0 kernel driver |
| transformers | (venv) | 5.14.1 |
| image | — | `nvcr.io/nvidia/vllm:26.08-py3`, arm64, digest `sha256:4b16878dc624fc3dcef3d9cf13564c148b602698219c846f275012d49cdb3b56`, config `sha256:20b5b6d2f470…`, built 2026-08-24, 43 layers, **10.91 GiB compressed / 23.78 GiB (25.5 GB) on disk**, pulled in **4 m 32 s** |
| build arch list | — | `TORCH_CUDA_ARCH_LIST=8.0 8.6 9.0 10.0 11.0 12.0+PTX` — **sm_121 is not in it**; the GB10 is served by the sm_120-family PTX path, and FlashInfer JIT reports `arch=sm121` at runtime |

## Which ladder flags the older version rejects

**None.** All seventeen options the step-7 command line carries are present in
0.27.1's `vllm serve --help=all` (2g) and the server echoed every one of them back
in its `non-default args` line (2l). `DROP_FLAGS` was built for this and was never
needed. The `qwen3` reasoning parser, the `qwen3_coder` tool parser,
`--kv-cache-dtype fp8`, `--speculative-config` MTP n=3, `--scheduling-policy
priority`, `--enable-prompt-tokens-details` and `--limit-mm-per-prompt` are all
accepted, and `Qwen3_5ForConditionalGeneration` / `Qwen3_5MTP` are both in
0.27.1's model registry.

**The NVFP4 checkpoint loads.** `quantization=compressed-tensors`, `Using
FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM`, `Selected
CutlassFP8ScaledMMLinearKernel for CompressedTensorsW8A8Fp8`, and the MTP head
resolves as `Qwen3_5MTP` — the same four lines the native engine prints.

## The battery, container against native, same box, same hour, same instrument

Configuration is identical on all four rows: Tier A step 7, MTP n=3,
`--gpu-memory-utilization 0.50`, `--kv-cache-dtype fp8`, `--max-model-len 65536`,
`--max-num-seqs 8`. tok/s, decode net of prefill.

| row | runtime | math | code EN | code DE | tech FR | reason FR | prose EN | prose FR | prose DE | **prose** | code | overall7 | acceptance | tok/fwd | ready |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mtp3` | native 0.28.0 | — | 22.9 | 20.0 | 19.0 | 25.2 | 17.1 | 17.0 | 16.2 | **16.77** | 21.45 | 19.63 | 0.543 | 2.63 | (Part D) |
| `mtp3b` | native 0.28.0 | 27.4 | 22.9 | 21.5 | 17.8 | 25.0 | 17.3 | 16.2 | 15.9 | **16.47** | 22.20 | 19.51 | 0.549 | 2.65 | 332 s |
| `docker-mtp3` | container 0.27.1 | 25.4 | 21.5 | 23.0 | 20.7 | 22.8 | 15.8 | 15.7 | 16.0 | **15.83** | 22.25 | 19.36 | 0.552 | 2.66 | **391 s** |
| `docker-mtp3b` | container 0.27.1 | 25.5 | 21.6 | 23.2 | 20.7 | 22.8 | 15.8 | 15.7 | 15.9 | **15.80** | 22.40 | 19.39 | 0.552 | 2.66 | (repeat) |

Means over the runs of each runtime, and the difference:

| | native 0.28.0 (2 runs) | container 0.27.1 (2 runs) | delta | noise floor |
|---|---:|---:|---:|---|
| prose mean | **16.62** | **15.82** | **−0.80 (−4.8 %)** | ±0.13 |
| prose EN | 17.20 | 15.80 | −1.40 | |
| prose FR | 16.60 | 15.70 | −0.90 | |
| prose DE | 16.05 | 15.95 | −0.10 | |
| code mean | 21.83 | 22.33 | +0.50 | |
| code DE | 20.75 | 23.10 | **+2.35** | |
| reasoning FR | 25.10 | 22.80 | **−2.30** | |
| technical explain FR | 18.40 | 20.70 | **+2.30** | |
| overall7 | 19.57 | 19.37 | −0.20 (−1.0 %) | |
| acceptance | 0.546 | 0.552 | +0.006 | |
| tokens/forward | 2.64 | 2.66 | +0.02 | |
| time to ready | 332 s | 391 s | +59 s (+18 %) | |

Both container runs are the same to within 0.03 on the prose mean and 0.03 on
`overall7`, so the container's own noise floor is at least as tight as the native
±0.13 and the −0.80 prose gap is **real, not sampling**.

## The mechanism behind the prose gap

Speculation is not the cause: acceptance (0.552 vs 0.546) and tokens per target
forward (2.66 vs 2.64) are, if anything, marginally *better* in the container. Nor
is memory: the KV pools are within 1 % of each other.

Two decode-path lines differ, and both favour 0.28.0:

```
container 0.27.1 : FlashInfer resolved query dtypes: prefill=torch.bfloat16, decode=torch.bfloat16,
                   decode_backend=flashinfer-native, kv_cache_dtype=torch.float8_e4m3fn, arch=sm121
native  0.28.0   : FlashInfer resolved query dtypes: prefill=torch.bfloat16, decode=torch.bfloat16,
                   decode_backend=xqa,               kv_cache_dtype=torch.float8_e4m3fn, arch=sm121
```

```
container 0.27.1 : WARNING [compilation.py:1458] CUDAGraphMode.FULL_AND_PIECEWISE is not supported with
                   spec-decode for attention backend FlashInferBackend
                   (support: AttentionCGSupport.UNIFORM_SINGLE_TOKEN_DECODE); setting cudagraph_mode=PIECEWISE
native  0.28.0   : (no such line — FULL_AND_PIECEWISE is kept; graph capture takes 0.25 GiB against the
                   container's 0.17 GiB)
```

0.28.0 picks the **`xqa` decode kernel** and keeps **full CUDA graphs** for the
speculative decode step; 0.27.1 falls back to `flashinfer-native` decode and
**piecewise** graphs. Free-prose probes are the most decode-bound of the eight and
lose the most (−1.4 on prose EN); the prefill-heavier and structured probes are
mixed, two of them favouring the container. That is the shape you expect when the
difference is in the per-decode-step path rather than in throughput as a whole.

Everything else the two engines report is the same: `attention block size 1600
tokens` for the mamba page size (so prefix caching still cannot hit on 24-64-token
prompts — the correction in `RUNS.md` holds for both engines), the same
`max_num_scheduled_tokens is set to 2048` speculative-decoding warning, the same
NVFP4 and DeepGEMM kernels, the same `FLASHINFER` attention backend selection.

## Other measured differences

| | native 0.28.0 | container 0.27.1 |
|---|---|---|
| KV pool at gmu 0.50, MTP n=3 | 32.56 GiB, **733,769 tok**, 11.20x | 32.9 GiB, **741,961 tok**, 11.32x |
| time to ready (warm caches on both) | 332 s (`mtp3b`) | **391 s** — of which `init engine` 166.3 s vs 124.0 s and `torch.compile` 83.0 s vs 47.7 s. The container starts from an **empty** compile cache (`HOME=/tmp` by design), so this is a cold-cache number against a warm one and is not a like-for-like engine comparison. |
| `free -h` after load | 71 Gi used / 49 Gi available (both servers) | 70 Gi used / 51 Gi available (container alone) |
| multimodal | image warm-up 200, `prompt_tokens=1041` | image warm-up 200, `prompt_tokens=1041` — identical. 0.27.1 additionally logs `treated as multimodal but has no registered multimodal processor; running in text-only mode`; both log `Disabled mm_prefix attention mode`. |
| `docker stats` at idle | — | cpu 1.45 %, mem 5.95 GiB RSS, 232 pids |

## Verdict

**The NGC 0.27.1 container changes nothing for the better on this box and costs
about 5 % of prose decode.** It is a working, fully supported second path — GPU,
NVFP4, MTP, fp8 KV, every ladder flag, no patches, no sudo, no daemon change — and
that is worth having as a fallback. It is not the path to serve from: the venv's
0.28.0 is newer, faster on the decode-bound probes, starts sooner, and has no
23.78 GiB image to keep in step. Nothing measured here argues for moving Tier A
into a container.

## What was created, changed and left behind

Created: `bench/02/docker/cross-check.md` (this file), `bench/02/docker/pull.txt`,
`bench/02/logs/vllm-a-docker.log`, `bench/02/logs/vllm-a-restored.log`,
`bench/02/logs/vllm-b-restored.log`,
`bench/02/battery/bench-matrix-docker-mtp3{,b}.{json,txt}`,
`bench/02/battery/snap-docker-mtp3{,b}-{pre,post}.txt`.
Changed: `bench/01/vllm/serve.sh` (the `RUNTIME=docker` branch and `DROP_FLAGS`;
the native path is byte-identical for `STEP=1…8`), `bench/02/README.md`,
`docs/results/02-tier-b-and-floor-deadline.md` (Part G and Acceptance only).
Left behind on purpose: the pulled image `nvcr.io/nvidia/vllm:26.08-py3` (25.5 GB)
and `nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04` (415 MB) from step 1.
Deleted: nothing. No sudo was used. No secret was written.

## The servers this task leaves running

| | Tier A | Tier B |
|---|---|---|
| PID | **1175190** | **1176880** |
| started | 2026-09-04T21:56:21Z | 2026-09-04T22:00:35Z |
| endpoint / model id | `http://127.0.0.1:8000`, `tier-a` | `http://127.0.0.1:8004`, `tier-b` |
| repo @ revision | `unsloth/Qwen3.8-27B-NVFP4` @ `57926ba…` | `Qwen/Qwen3.5-4B` @ `851bf6e…` |
| configuration | `bench/01/vllm/serve.sh` **STEP=8** (DFlash2 n=7), gmu 0.50 | `bench/02/vllm-b/serve.sh` **STEP=7**, gmu 0.20 |
| time to ready | 235 s | 164 s |
| KV pool | 31.29 GiB, 511,437 tok, 7.80x | 263,868 tok, 16.11x |
| log | `bench/02/logs/vllm-a-restored.log` | `bench/02/logs/vllm-b-restored.log` |
| `/health` | 200 | 200 |
| warm | yes, `bench/01/warmup.py` at 22:03Z | yes, at 22:03Z |

Two numbers moved against the Part D/E table and are recorded rather than
explained away: Tier A's KV pool is **511,437 tokens (7.80x)** against Part E's
507,839 (7.75x) for the same STEP=8 configuration, and Tier B's is **263,868
tokens (16.11x)** against Part B's 308,709 (18.84x). Both engines profile free
memory at start-up on a unified-memory part, so the pool depends on what the box
happened to be holding at that moment; the Tier B figure is the more visibly
different because it was started while a freshly loaded Tier A was still settling.
Both are comfortably above the traffic Part D measured.

---

## Correction (final review, before commit)

Two derived cells above were recomputed from the `/metrics` deltas this file
records, and were wrong:

- **container acceptance is 0.552, not 0.553**, and the folded delta against
  native is **+0.006, not +0.007**. `docker-mtp3` pre/post are
  `accepted 40 / draft_tokens 66` and `3594 / 6501`, so the delta is
  3,554 / 6,435 = 0.5523; `docker-mtp3b`'s delta is identical. 0.553 is the
  *cumulative post total* (3594 / 6501), not the delta the method uses.
  Native 0.546 and both `tok/fwd` 2.66 are unaffected.
- **container `overall7` is 19.37, not 19.38**, and the delta is
  **−0.20 (−1.02 %)**: the mean of the unrounded 19.3571 and 19.3857, not of the
  rounded 19.36 and 19.39. Native 19.57 (19.5714) is unaffected.

Also recorded here rather than silently edited: this file's step-2 note that the
0.27.1 server "echoed every one of them back" in its `non-default args` line is
true of **15 of the 17** options — `--port` and `--tensor-parallel-size` are
absent because the values passed equal vLLM's own defaults, not because they were
rejected. Nothing was dropped and the conclusion is unchanged.
