# 860: the native libraries' first run: what they read, execute and try to reach

Brief 860, gx10-2 (gx10-1 read over ssh, read only), 2026-12-06. Method: 857's. Scripts and raw:
`bench/860/` (`run_venv.sh`+`venv_bench.py`, `run_stt.sh`+`stt_load.py`, `run_d3.sh`/`run_tts.sh`+`http_load.py`,
`run_vllm_copy.sh` for Tier B/A, `tally.py`); per arm `raw/<arm>/{strace.log,tally.txt,load.log,...}`
(TTS's strace gzipped). No personality.md audit row moved: tooling and deployment, not behaviour.

## The bench

Each arm: `docker run --network none` (lo only), the LIVE venv / build / image and models mounted read-only,
host `strace -f` (6.8) inside the container (`connect, sendto, sendmsg, sendmmsg, socket, bind, execve, openat,
open, readlink, statx, newfstatat`), the arm's libraries exercised as our process uses them for 900 s; the load
(where there is a server) from a second container on the bench's netns (`--network container:`), not traced.
Counted by `python3 -I bench/860/tally.py <strace.log> <own trees...>`: an "outside" open is a successful
open of a path under none of the library's own trees (interpreter, venv, build, model, /out). Nothing live was
touched; each bench stopped by its own name. MemAvailable lowest read 27.3 GiB (22:01Z, d3 arm; read before and during each arm), floor 16 GiB.
A positive control: the same strace inside a root vLLM container caught a test `connect` to 1.1.1.1:443
(`ENETUNREACH`), so the method sees an attempt when there is one.

| arm (UTC) | what ran | load | result |
|---|---|---|---|
| venv 21:20-21:35 | uv cpython 3.12.14 + live venv + perception's `uv run --with` overlay (copied from gx10-1 `~/.cache/uv/archive-v0/x3QYJVr98DZPAVuY`, the path the live tick maps) + scrfd 1920x1088 plan from gx10-1 | in-process, 760 loops | `runs 760 seconds 900.9` |
| stt 21:35-21:51 | `nemo-speech serve` x2 as both units (streaming 0.6b + diar on :18891; parakeet v2 `--access-log` on :18894) | WS utterance + POST every 10 s | `ws 67 post 67 errors 0` |
| d3 21:51-22:06 | `llama-server` b11577, the unit's flags, `LLAMA_ARG_OFFLINE=1` | chat completion every 10 s | `d3 ok 79 errors 0` |
| tts 22:06-22:23 | image `85d459f30d60` as the unit runs it (its `-e` switches, run_server.py, a copy of the voice store) | `/v1/audio/speech` every 10 s | `tts ok 80 errors 0` |

## The table

Connection attempts below exclude the bench's own lo server sockets (listeners and replies to the load).
"Outside" opens left out of every row because every CUDA process makes them: `/etc/ld.so.cache`,
glibc and `libcuda`, `/proc/driver/nvidia/params`, `/proc/cpuinfo`, `/proc/devices`, `/sys/devices/system/{node,memory}`,
the PCI `numa_node`, `/etc/nvidia/nvidia-application-profiles-rc.d/`, and the CUDA driver's one `connect`
to the local MPS socket `/tmp/nvidia-mps/control` (ENOENT; a unix socket, not a network).

| library, version | loaded live in | files read outside its tree | commands executed | connection attempts | documented switch |
|---|---|---|---|---|---|
| numpy 2.5.2 + scipy-openblas64 (`bb25d554`, same sha256 both boxes) | gx10-1 brain, perception-tick; TTS (own copy) | glibc, libz/libstdc++; `numpy.random` -> Python `secrets`/`hmac` reads `/etc/ssl/openssl.cnf` once | nothing | nothing | none needed |
| tokenizers 0.23.2 | gx10-1 brain (embed) | nothing | nothing | nothing | none needed |
| sqlite_vec 0.1.9 | gx10-1 brain (store) | `/dev/urandom` once | nothing | nothing | none needed |
| OpenCV headless 5.0.0.93 (bundles ffmpeg 62, OpenSSL 1.1.1k, OpenBLAS 0.3.15) | perception-tick | `/proc/sys/crypto/fips_enabled` (absent), `/sys/fs/cgroup/cpu.max` | nothing (VideoWriter mp4v every 60 s, to a file) | nothing | none needed |
| TensorRT 11.3.0.99 (+ cuda-python 13.4.1, cuda-pathfinder 1.8.1) | perception-tick | CUDA set above; `/usr/local/cuda/lib64/libnvrtc.so.13` | `/sbin/ldconfig -p` once (cuda-pathfinder's `ctypes.util.find_library("dl")`) | nothing | none needed |
| nemo-speech 0.1.0 (libnemo_speech_{asr,nmt,tts}, libllama, ggml 0.12.0, cublas 13, gomp) | STT `stt-nemo-speech`, `stt-second-pass` | `libanl`; CUDA set | nothing | nothing | none; a model NAME (not a path) makes it exec `curl` to `https://huggingface.co` (strings); both units pass local paths and no `curl` was looked up |
| llama.cpp b11577 (llama-server, libllama, -common, mtmd, ggml 0.26.0, cublas 13) | d3 `decision-d3-flash` | `/proc/meminfo` x14; CUDA set | nothing | nothing | `LLAMA_ARG_OFFLINE=1` (live since 844); `-hf`/`-dr` download code is present, unused |
| TTS image `85d459f30d60`: torch 2.14.0+cu130, triton 3.8.0, numba 0.67.0 / llvmlite 0.49.0, scipy 1.18.1 (+ sklearn 1.9.0, pandas 3.0.5, torchaudio 2.11.0, transformers 4.57.6, tokenizers 0.22.2, onnxruntime 1.29.0, soundfile, sox) | `tts-qwen3-vc` container | `/etc/passwd`+`nsswitch.conf` (uid lookup; 4 `connect`s to `/var/run/nscd/socket`, ENOENT), `/etc/os-release`, `/proc/sys/kernel/random/boot_id` (filelock), `/proc/mounts`, `/proc/stat`, `/sys/class/drm` | at start only (last exec 22:07:50, 1 s after the first request): `sh -c "sox -h"` (pysox import probe), triton builds its driver (`gcc`, `cc1`, `as`, `collect2`, `ld`), `ptxas-blackwell` 96 runs (18 `--version`), `nvidia-smi --query-gpu=clocks.max.sm` (inductor), `ldconfig -p` x3, `file -b` (not installed), one inductor compile worker | nothing (one `bind` of `::1` port 0, an IPv6 probe; no `connect`) | the unit's `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`, `HF_HUB_DISABLE_TELEMETRY`, `DO_NOT_TRACK`, `ORT_DISABLE_TELEMETRY` (set in the bench as live) |
| Tier B image `fc120ece0a38` (vLLM), copy 22:27:52-22:48:31Z, served 22:32:53Z, 86 completions all 200 | `tier-b-qwen36-a3b` | nscd socket x6 (ENOENT), `/etc/passwd`; caches under /root/.cache (raw `tierb/tally.txt`) | at start only: `ptxas` 150, `nvcc` 4, `which nvcc` 5, `ldconfig -p` 6, `uname` 2, `as` 1, python workers 5 | **14 DNS** to the resolver `10.0.0.1:53` (ENETUNREACH), all 22:28:35-36Z: torch.distributed Gloo's "Unable to resolve hostname" (as 844); `OutNoRoutes` 14 then flat through 15 min of serve; usage file absent | `VLLM_NO_USAGE_STATS`, `DO_NOT_TRACK` (844) govern the reporter; the Gloo lookup's switch is `GLOO_SOCKET_IFNAME=lo`, NOT set (see below) |
| Tier A image `d464f3b466fa` (vLLM) | gx10-1 `qwen38-flash` | **not read**: gx10-1 window (plan below) | | 844: usage file absent 35 min | same, plus `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` |

Nothing in the four library arms tried to connect. The Tier B copy's one attempt is Gloo resolving the
container's own hostname at start (a DNS query naming the host, to the box's resolver; not a vendor report).
Live Tier B runs `--network host`, where the box's name is in `/etc/hosts`, so it likely never queries; not
verified live (no exec). Its documented switch, `GLOO_SOCKET_IFNAME=lo` in the unit, is NOT added: it is
untested in a copy, and the unit takes it only at a restart. **No switch was added; no code changed.**
Not in the brief's list and not exercised: nvidia-nvimgcodec 0.9.0.20 (mapped in perception-tick, 9 .so).
No telemetry artefact in any arm: 0 matches of `Microsoft|mat-debug|/tmp/.ses|blkid|machine-id` in the four logs.

## Tier B (run)

Stopped by the coordinator 22:27:41Z (TTS with it, `Requires=`), restore timer `hexapod-860-restore`
armed first. `BENCH_OUT=... bench/860/run_vllm_copy.sh tierb 900`: raw `bench/860/raw/tierb/` (`watch.log`
15-s `OutNoRoutes`/`UdpOut`/MemAvailable, `tally.txt`, `server.log`, `strace.log.gz`). Copy stopped by name
22:48:31Z and gone; live restart and timer disarm are the coordinator's.

## Tier A (gx10-1 window, the coordinator's to run; not read)

Known: 844 proved the usage file absent on the recreated container over 35 min; its env, one name per read
(read 2026-12-06 in this brief): `VLLM_NO_USAGE_STATS=1`, `DO_NOT_TRACK=1`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`
present, `HF_HUB_DISABLE_TELEMETRY` absent.
Its image is Ubuntu 24.04.3 (`docker create`/`cp`/`rm`), gx10-1 has strace 6.8: strace inside the copy works
there as it does here. The copy's config, read field by field from `docker inspect qwen38-flash`: image
`sha256:d464f3b4...`, entrypoint `vllm serve`, `--ipc host`, shm 64 MiB, memory 96 GiB, caps SYS_NICE+SYS_PTRACE,
memlock/stack ulimits, all GPUs, the ten `qwen38-mia-runtime` patch binds ro, the HF and vLLM caches, the
argv exactly (port 18300, 127.0.0.1); all in `run_vllm_copy.sh` arm `tiera`, network `none` in place of `host`.
Window: stop the live container by `live_plan.py`'s route (restore timer first, the line to planning at the
stop), then from the gx10-1 checkout once 860 is pulled: `BENCH_OUT=/home/ryan/build/bench860
bench/860/run_vllm_copy.sh tiera 900` (the copy, its 15-s counter, the load, the usage-file read, its stop),
then the live start by the same route. Length: 844's Tier A recreate took 10 min to serve, so ~10 + 15 + ~10.
Read after: `python3 -I bench/860/tally.py $BENCH_OUT/tiera/strace.log /usr /root/.cache /proc/self /out`.
The script runs `docker run` on gx10-1 (two containers: the copy and its load): that is the coordinator's run.

## The Pi (listed, nothing run)

`body` 0.8.33 wheel: `dependencies = []`, installed `--no-deps` into the robot's `/venvs/apps_venv`.
Module scope: the standard library only (held by `tests/body/test_shell_packaging.py`). Lazy imports inside
functions, from apps_venv's own install: `gi` (PyGObject, GStreamer 1.26.2: the camera), `reachy_mini` (the
SDK: `ReachyMini`, `utils.create_head_pose`, `media.audio_doa.AudioDoA`), `serial` (pyserial: the eyes),
`sounddevice` (PortAudio: audio), `audioop`.
