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
| Tier A image `d464f3b466fa` (vLLM), copy 22:55:22-23:43:10Z, **startup read only (never served; host OOM)** | gx10-1 `qwen38-flash` | nscd socket x8, nvidia-mps socket x3 (ENOENT); `/proc/sys/crypto/fips_enabled`; CUDA libs; caches under /root/.cache (raw `tiera/tally.txt`) | at start only (22:55:23-22:56:12Z): triton builds `cuda_utils.c` (`gcc`, `cc1`, `as`, `collect2`, `ld`), `nvcc --version`/`-V`, `ptxas --version`, `ldconfig -p`, `uname -p`, `which nvcc`, `file -b` (not installed), `humming` launcher/nvrtc python workers, multiprocessing spawn | **14 DNS** to `10.0.0.1:53` (ENETUNREACH) at 22:56:12Z, the Gloo hostname lookup as Tier B; 1 UDP `connect` each to `8.8.8.8:80` and `[2001:4860:4860::8888]:80` at 22:56:01Z (ENETUNREACH; vLLM's local-IP probe, a UDP `connect` sends nothing: `UdpOut` 0); one AF_UNIX `/tmp/<uuid>` (ZMQ IPC); `OutNoRoutes` 15 total; request path UNREAD | as Tier B; `GLOO_SOCKET_IFNAME=lo` not set |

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

## Tier A (run; startup only)

Run by the coordinator on gx10-1 from a detached worktree of this branch: restore timer
`hexapod-860-tiera-restore` armed 22:54:51Z, live `qwen38-flash` stopped 22:55:22Z (`docker stop -t 30`),
`BENCH_OUT=/home/ryan/build/bench860 bench/860/run_vllm_copy.sh tiera 900`, live started 23:43:10Z,
serving 23:52:50Z, timer disarmed. Raw `bench/860/raw/tiera/` (`watch.log`, `tally.txt`, `strace.log.gz`,
`oom-2305.txt` = `journalctl -k --since "2026-12-06 23:05:00" --until "2026-12-06 23:05:30"`).

The copy never served. Its flags equal the live argv's (`--memory 103079215104`, `--gpu-memory-utilization 0.700`,
`--max-num-seqs 4`, `--max-model-len 262144`; read from `docker inspect qwen38-flash`, one field per read),
yet MemAvailable fell from 118.7 GB (22:56:07Z) to 0 (22:56:38Z) and stayed there to 23:41Z; NVRM
`NV_ERR_NO_MEMORY` from 22:56:24Z; the global OOM killer from 23:05:08Z took pipewire, wireplumber, dbus,
gpg-agent and at 23:10:13Z the live brain (down to 23:52:50Z; an incident, `docs/rules/incidents.md`).
The 23:05:08Z report's Mem-Info: anon 3.8 GB (copy's `vllm` 1.7 GB, `EngineCore` 0.7 GB, `Worker` 1.1 GB RSS),
shmem 0.26 GB, slab 0.8 GB, pagecache 0.27 GB, free 0.6 GB of 127 GB managed: about 121 GB was held
outside every process, by the driver (GPU allocations on the shared memory are not in RSS and, by this,
not under the container's `--memory`). Nothing in the script (no `--tmpfs`; shm 64 MiB as live) names a
removable cause, so no rerun: **the request path of Tier A is unread** and the row above is the finding.
For any future engine copy on gx10-1 the window script carries `--oom-score-adj=1000` on the copy and a
host-side watcher that stops the copy by its container name and starts live Tier A when MemAvailable is
under 16 GB on two reads 10 s apart, or when the copy is not serving 15 min after its start.

## The Pi (listed, nothing run)

`body` 0.8.33 wheel: `dependencies = []`, installed `--no-deps` into the robot's `/venvs/apps_venv`.
Module scope: the standard library only (held by `tests/body/test_shell_packaging.py`). Lazy imports inside
functions, from apps_venv's own install: `gi` (PyGObject, GStreamer 1.26.2: the camera), `reachy_mini` (the
SDK: `ReachyMini`, `utils.create_head_pose`, `media.audio_doa.AudioDoA`), `serial` (pyserial: the eyes),
`sounddevice` (PortAudio: audio), `audioop`.

## 875: nvidia-nvimgcodec 0.9.0.20 (the row 860 left out)

Brief 875, gx10-2 (gx10-1 read over ssh, read only), 2026-12-07 17:06:27-17:21:29Z. Method: the venv arm's.
Scripts `bench/860/run_nvimgcodec.sh` + `nvimgcodec_bench.py` + `tally_writes.py`; raw `bench/860/raw/nvimgcodec/`
(`strace.log`, `tally.txt`, `run.stdout`, `watch.log`, `hashes.txt`). Measurement only: nothing built, nothing
restarted, perception on gx10-1 not stopped, nothing copied onto gx10-1.

**What perception calls** (`grep -rn nvimgcodec perception/src`): `ingest_head._NvImgCodecDecoder` builds
`nvidia.nvimgcodec.Decoder()` with no arguments (default backends, default CUDA stream; no stream is passed
anywhere), `decode(<jpeg bytes>)`, once on `WARMUP_JPEG` at start; `faces_stage.as_bgr` then does
`numpy.asarray(image.cpu())`. No `Encoder`, no `CodeStream`, no `__cuda_array_interface__` use in perception.

**What was copied** (gx10-2 `/home/ryan/bench875/sp`, `rsync` reading `ryan@192.168.88.1:` from
`~/.cache/uv/archive-v0/x3QYJVr98DZPAVuY/lib/python3.12/site-packages`, the path the live tick maps):
`nvidia/` (`nvimgcodec`), `nvidia_nvimgcodec_cu13-0.9.0.20.dist-info`, `numpy`, `numpy-2.5.2.dist-info`,
`numpy.libs`. Not tensorrt, not cuda-python: the calls import neither. The package imports only its own
`nvimgcodec_impl` (`grep -hE "^(import|from)" nvidia/nvimgcodec/*.py`).

**Hashes** (`sha256sum`, both boxes, commands in `hashes.txt`): 38 copied `.so*` files (nvimgcodec 17 incl.
`libnvimgcodec.so.0` `2e776c0a`, `nvimgcodec_impl.cpython-312` `7b70ba0f`, `libnvjpeg_ext` `f97e7fca`,
`libnvjpeg2k_ext` `c824de53`; numpy and numpy.libs 21) and the system set: `libcuda.so.580.173.02` `a13f3101`,
`libnvjpeg.so.13.0.1.86` `ae5a5fd1`, `libnvrtc.so.13.0.88` `64db9c3f`, `libnvrtc-builtins.so.13.0.88` `84f1c503`,
uv cpython 3.12.14 `python3.12` `8f7e5df4` / `libpython3.12.so.1.0` `360962e2`. `diff` of the two lists: none.
So gx10-2 stands for gx10-1 here; no system library was copied.

**The run**: `BENCH_OUT=/home/ryan/bench875/runs SP=/home/ryan/bench875/sp bench/860/run_nvimgcodec.sh run900 900`.
Image `nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04` (`f8ef28f579ea`, already on the box, as 860), `--network none`,
`--gpus all`, uid 1000, `/sp`, uv python and `/usr/local/cuda-13.0` read-only, `/work` the only writable mount;
host strace 6.8 inside, `-f -e trace=%network,%file,execve,write`. The bench made its own still: a 1920x1088
gradient + noise patch, `nvimgcodec.Encoder().encode(frame, "jpeg")` once (169,357 bytes; stage `make`,
perception never encodes), then perception's two calls at ~10 Hz: `runs 8545 seconds 900.1 shape (1088, 1920, 3)
buffer_kind ImageBufferKind.STRIDED_DEVICE` (`run.stdout`). Loaded: `libnvjpeg.so.13` -> the cuda-13.0 file
above, `libcuda.so.1` -> `.580.173.02`; `libnvrtc` not opened by these calls (on gx10-1 it is TensorRT's, 860).
nvJPEG2000/nvTIFF absent, as live: the extensions print their load failure and register nothing.
MemAvailable (`/proc/meminfo`, every 15 s, `watch.log`): lowest 41.8 GiB (17:06:41Z), floor 16 GiB.

**Connect**: one, `connect` AF_UNIX `/tmp/nvidia-mps/control` = ENOENT at 17:06:27Z (CUDA driver init; the MPS
socket 860 lists for every CUDA process). One `bind` of the abstract AF_UNIX `@cuda-uvmfd-4026533906-58`
(the driver's UVM fd passing, local). No AF_INET/AF_INET6 socket, no `sendto/sendmsg`, no `execve` beyond
python itself. `python3 -I bench/860/tally_writes.py raw/nvimgcodec/strace.log` -> `tally.txt`.

**Writes outside /work** (open with WRONLY/RDWR/CREAT/TRUNC, unlink, symlink, mkdir, rename...): none to a
file. Succeeded: `/dev/nvidiactl`, `/dev/nvidia0`, `/dev/nvidia-uvm` opened O_RDWR (the GPU device nodes) and
`/proc/self/task/<tid>/comm` x2 (thread naming). Failed: driver's `unlinkat`+`symlinkat` of `/dev/char/195:0`,
`195:255`, `498:0` (ENOENT, read-only /dev/char), `/dev/shm/cuda_injection_path_shm` (ENOENT), one
`unlinkat("")`. Inside /work: the bench's marks and the driver's empty `$HOME/.nv/ComputeCache` directory.
All of it at import/first decode (17:06:27-28Z); from the loop's first mark to its last, **zero** traced calls
in 900 s. No telemetry: 0 of `Microsoft|mat-debug|/tmp/.ses|blkid|machine-id` in the log.

| library, version | loaded live in | files read outside its tree | commands executed | connection attempts | documented switch |
|---|---|---|---|---|---|
| nvidia-nvimgcodec-cu13 0.9.0.20 (+ nvJPEG 13.0.1.86) | perception-tick | CUDA set; GPU device nodes rw | nothing | nothing (MPS socket only) | none needed |
