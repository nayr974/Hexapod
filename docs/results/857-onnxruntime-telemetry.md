# 857: onnxruntime's telemetry: what it read, what it tried to send, what is set now

Brief 857 (and planning's four additions), gx10-2, gx10-1 read over ssh, 2026-12-06.
Raw: `bench/857/` (`tally.txt`, `fields.txt`, `raw/sw-*/strace.log`); scripts
`bench/857/{run_bench.sh,ort_bench.py,fields.py}`. No personality.md audit row moved:
tooling and deployment, not behaviour.

## The wheel, the switch

Both live venvs hold onnxruntime 1.29.0 with the same pybind .so
(`sha256=A8Zm-5gpRSkgbVmfYCxnhvLuJQNGLEzOqkqeQDMRlJk`, 25587400 B); the TTS image
holds 1.29.0 too (`build_and_package_info.py`, by `docker cp`). The .so carries
Microsoft's 1DS client (`core/platform/posix/telemetry.cc`), the collector
`https://mobile.events.data.microsoft.com/OneCollector/1.0`, the variable
`ORT_DISABLE_TELEMETRY` and the API `disable_telemetry_events()`. **Only
`ORT_DISABLE_TELEMETRY=1` present when onnxruntime is imported stops it**; the API
alone, or the variable set after the import, stops nothing.

## The bench

`docker run --network none` (lo only; `unshare -rn` and `PrivateNetwork=` are
refused here) from `nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04`, live venv and uv
python mounted read-only, host `strace -f` (connect, send*, socket, execve, openat),
the collector's name mapped to 127.0.0.1. bge-small once a second for 900 s.

| arm | switch | TCP :443 | DNS :53 | sh/blkid/hostname | machine-id | cmdline | store |
|---|---|---|---|---|---|---|---|
| sw-0 | none | 9 | 36 | 1/1/1 | 1 | 1 | made |
| sw-api | API call only | 10 | 40 | 1/1/1 | 1 | 1 | made |
| sw-late | variable after the import | 10 | 40 | 1/1/1 | 1 | 1 | made |
| sw-env, sw-early, sw-1 | variable at start / before import (+API) | 0 | 0 | 0 | 0 | 0 | none |

Unswitched it read `/etc/machine-id`, `/etc/os-release`, `/proc/cpuinfo`,
`/proc/self/cmdline`, ran `sh -c "echo \`blkid; hostname\`"`, made
`~/.cache/Microsoft/DeveloperTools/.onnxruntime/{deviceid,onnxruntime.db}`, wrote
`/tmp/.ses` and `/tmp/mat-debug-<pid>.log`, and tried the collector 9 times (+10 s to
+783 s, backoff); every attempt blocked, no `send*` call.

## 1. What the events carry (`fields.txt`: a probe with a KNOWN hostname and machine-id)

11 event kinds (900 s: EpDeviceUsage 10, SystemMetrics 9, RuntimePerf 9, one each of
ProcessInfo, SessionCreationStart, SessionCreation, SessionCreationEnd, ModelLoadStart,
ModelLoadEnd, RegisterEpLibraryStart, RegisterEpLibraryEnd).
Every event: `AppSessionGuid`, `EventInfo.Level`, `LibraryVersion` (1.29.0),
`sessionId`; envelope: tenant id, device id `c:<sha256 of the deviceid file's GUID>`,
OS version and name ("24.04.3 LTS (Noble Numbat)"), app id = the executable path
(`/home/ryan/repos/Hexapod/.venv/bin/python`), SDK version and install/session ids.
- ProcessInfo: `architecture` arm64, `deviceClass` Desktop, `osDescription`,
  `processorCount`, `runtimeVersion`, `totalMemoryMB`, `DeviceInfo.Status` New.
- SessionCreation: `modelFileName` model.onnx, `modelGraphName` torch_jit,
  `modelProducerName` pytorch, `modelProducerVersion` 2.0.1, `domainToVersionMap`,
  `executionProviderIds` CPUExecutionProvider, `hardwareDeviceTypes` CPU,
  `hardwareVendorIds`, `irVersion`, `loadedFrom`, `usefp16`, `OrtProgrammingProjection`.
- *End events: `isSuccess`, `errorCode`, `errorCategory`; RegisterEpLibrary*: `registrationName`.
- EpDeviceUsage: provider type, hardware device type/id/vendor, `assignedNodeCount`,
  runs and run duration since last. RuntimePerf: `totalRuns`, `totalRunDuration`,
  `totalRunDurationPerBatchSize` ("1: 558419"). SystemMetrics: user/system CPU time,
  max RSS, page faults, context switches.

Plainly: **the username and a home path: YES** (the executable path).
**A model's name: its FILE NAME and graph/producer: YES**; its path or repo: no.
**Hostname, machine-id, blkid's output, or md5/sha1/sha256 of them: NOT FOUND** (searched
in every payload). The device id is random per store (two probes with the same
machine-id and hostname made different GUIDs). **Command line: not found** (read, not
carried). **Prompt or input: not found.** blkid printed nothing inside the bench; on the
host, `blkid` as ryan prints 293 B, and whether a host run carries it is not measured.

## 2. The live boxes: known and not known

| process | onnxruntime 1.29.0 since | process up since | store now (copy, `mode=ro`) |
|---|---|---|---|
| gx10-1 brain | venv install 2026-09-05 05:56Z (.so), store created 09-05 05:56:50Z | restarted 19:45:31Z with the variable: .so mapped, store NOT open | events 0, settings 0; db 45056 B, WAL 4284832 B |
| gx10-1 perception-tick | in the venv; the tick maps no onnxruntime (TensorRT) | 19:45:32Z | (same store) |
| gx10-2 test runs | venv install 2026-09-07 10:07Z, store created 09-07 10:15Z | per run | events 117 at 18:52Z, 0 at 19:47Z; db 32768 B |
| gx10-2 TTS container | image 85d459f30d60 | container started 13:08:05Z | events 0, settings 0; db 4096 B, WAL 45352 B |

Tables in every store: `events(record_id, tenant_token, latency, persistence,
timestamp, retry_count, reserved_until, payload)`, `settings(name, value)`. An empty
queue beside a 4.3 MB WAL fits upload-then-delete and proves nothing more; the same
holds for gx10-2's 117 to 0. Not known: whether any event left either box.

## 3. Existing files, untouched (Ryan: delete or keep)

| where | path | size |
|---|---|---|
| gx10-1 | `~/.cache/Microsoft/DeveloperTools/.onnxruntime/` deviceid, .db, .db-shm, .db-wal | 36, 45056, 32768, 4284832 B |
| gx10-1 | `/tmp/.ses`; `/tmp/mat-debug-*.log` (35 files) | 51 B; 298 B total |
| gx10-2 | `~/.cache/Microsoft/DeveloperTools/.onnxruntime/` deviceid, .db | 36, 32768 B |
| gx10-2 | `/tmp/.ses`; `/tmp/mat-debug-*.log` (615 files) | 51 B; 148 B total |
| TTS container | `/tmp/.cache/Microsoft/DeveloperTools/.onnxruntime/` deviceid, .db, -shm, -wal; `/tmp/.ses`; `/tmp/mat-debug-1.log` | 36, 4096, 32768, 45352; 51; 0 B (gone at its next `--rm` restart) |

## 4. Other native runtimes in live processes (from `/proc/PID/maps`, names only)

First-run reading (what it reads, execs, connects) done: onnxruntime only (this brief).
**Not read**: gx10-1 brain: numpy (+numpy.libs OpenBLAS), tokenizers, sqlite_vec, PIL,
pydantic_core, httptools, watchfiles, websockets, yaml, rpds. perception-tick:
TensorRT (tensorrt_libs/bindings), cv2 (OpenCV), nvidia/cuda libs, nvjpeg, nvrtc,
numpy. STT x2 (`nemo-speech`): libnemo_speech_{asr,nmt,tts}, libllama, ggml
(cpu/cuda), cublas, gomp. d3: llama.cpp (libllama, ggml, mtmd), cublas. TTS: torch,
torchaudio, torchvision, triton, numba/llvmlite, scipy, sklearn, pandas, numpy,
tokenizers, safetensors, soxr, soundfile, onnxruntime (857), cuda, nvidia.
**Not readable**: Tier B and Tier A containers (root; maps refused); the body on the
Pi (no route from gx10-2 without touching it). ctranslate2 and sentencepiece: in no
live map read here.

## What is set now (review/857)

`ort_quiet.load_onnxruntime()` (byte-identical in brain and perception) sets the
variable, imports, makes the API call, warns if onnxruntime came first. Every site goes
through it: `brain/gateway/embed.py:146`, `brain/gateway_voice/vad.py:217`,
`perception/onnx_runtimes.py:253`, `tests/rules/test_612…py:204`; `tests/conftest.py`
sets it for the suite. `deploy/{brain,perception}.env.example` and the TTS unit's
`-e` carry `ORT_DISABLE_TELEMETRY=1`. `test_857_onnxruntime_telemetry_off.py`: red on
origin/main 9b4cbea0e (10 of 10), green here. LIVE on gx10-1 since 19:45:32Z (brain,
perception); gx10-2's TTS takes it at pull, `daemon-reload`, restart `tts-qwen3-vc`.
