# 857: onnxruntime's telemetry: what it read, what it tried to send, what is set now

Brief 857, gx10-2 (gx10-1 through ssh, read only), 2026-12-06. Raw output: `bench/857/`
(`tally.txt`, `sw-0-event-store.txt`, `raw/sw-*/strace.log`). The scripts are
`bench/857/run_bench.sh` and `bench/857/ort_bench.py`.

## The wheel

| venv | onnxruntime | `onnxruntime_pybind11_state…so` (RECORD) |
|---|---|---|
| gx10-2 `/home/ryan/repos/Hexapod/.venv` | 1.29.0, `cp312-manylinux_2_28_aarch64` | `sha256=A8Zm-5gpRSkgbVmfYCxnhvLuJQNGLEzOqkqeQDMRlJk`, 25587400 B |
| gx10-1 `/home/ryan/Repos/Hexapod/.venv` | 1.29.0 | the same hash and size |

The .so carries Microsoft's 1DS client (`Microsoft::Applications::Events`,
`onnxruntime/core/platform/posix/telemetry.cc`). Its strings include the
collector `https://mobile.events.data.microsoft.com/OneCollector/1.0` and two
switches. The first is an environment variable, `ORT_DISABLE_TELEMETRY`. The
second is the Python API, `onnxruntime.disable_telemetry_events()` /
`enable_telemetry_events()`, documented in the .so as "Disables
platform-specific telemetry collection". The Python sources mention only the
API. No build flag can be set from outside a built wheel.

## The bench (network-less)

`docker run --network none` (no interface but `lo`) from
`nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04`, with the live venv and uv's python
mounted read-only at their own paths and `--user 1000:1000`. The command runs
under the host's `strace -f` for `connect,sendto,sendmsg,sendmmsg,socket,bind,
execve,openat,…`. `--add-host mobile.events.data.microsoft.com:127.0.0.1`
turns an upload into a visible connect on `lo`. Without a network namespace
there is no route out: `unshare -rn` and `systemd-run --user -p
PrivateNetwork=yes` are both refused here ("lack privileges for network
namespace, proceeding without"), so neither was used. The bench loads bge-small's
`onnx/model.onnx` on the CPU provider and runs it once a second for 900 s
(891 runs), then exits cleanly. There were six arms, all at once, 18:55 to 19:12Z.

| arm (`grep -c` per log, `tally.txt`) | switch | TCP :443 (collector) | DNS :53 | sh/blkid/hostname | machine-id | cmdline | 1DS store |
|---|---|---|---|---|---|---|---|
| sw-0 | none | 9 | 36 | 1/1/1 | 1 | 1 | made |
| sw-api | `disable_telemetry_events()` before the first session | 10 | 40 | 1/1/1 | 1 | 1 | made |
| sw-late | variable set in-process AFTER `import onnxruntime` | 10 | 40 | 1/1/1 | 1 | 1 | made |
| sw-env | `ORT_DISABLE_TELEMETRY=1` in the environment from start | 0 | 0 | 0 | 0 | 0 | none |
| sw-early | the variable set in-process BEFORE the import (+ the API) | 0 | 0 | 0 | 0 | 0 | none |
| sw-1 | variable from start + the API | 0 | 0 | 0 | 0 | 0 | none |

**What it could read, unswitched.** At the first session it read `/etc/machine-id`,
`/etc/os-release`, `/proc/cpuinfo` and `/proc/self/cmdline`. It ran
`sh -c "echo \`blkid; hostname\`"`, so blkid scanned `/dev`'s block devices. It
created `~/.cache/Microsoft/DeveloperTools/.onnxruntime/{deviceid,onnxruntime.db}`
and wrote `/tmp/.ses` and `/tmp/mat-debug-<pid>.log`. On gx10-2, `/tmp` holds 615
such debug logs from earlier runs; gx10-1's holds 34. The cmdline read is what
the 851 crash ran its regex over.

**What it tried to send.** It made nine upload attempts in 900 s on a backoff, at
+10, 13, 25, 45, 76, 168, 310, 607 and 783 s after start. Each was a TCP connect to
the collector's address on 443, with four DNS connects to the resolver beside it.
All were blocked: TCP got `EINPROGRESS` with nothing listening on `lo`, DNS got
`ENETUNREACH`, and no `send*` call was made. The store held 36 queued events at
exit (`sw-0-event-store.txt`): `EpDeviceUsage` 10, `SystemMetrics` 9,
`RuntimePerf` 9, and `ProcessInfo`, `SessionCreation*`, `ModelLoad*` and
`RegisterEpLibrary*` once each. `ProcessInfo` carries a device id, a session
GUID, the OS version, the process's executable path (`…/.venv/bin/python`),
network type ("Unmetered", "Wired"), architecture, CPU count, total memory and the
library version. Every event carries the device id (the `deviceid` file's).

**On the live boxes (not proven sent).** gx10-1's brain (pid 750018) maps the
.so and has `onnxruntime.db` open (WAL written 19:00:33Z; 0 queued events beside a
4.28 MB WAL, consistent with upload-and-delete, inferred). gx10-2's store held 117
events from the suite (18:46-18:48Z). The TTS container maps the .so, keeps a store
under `/tmp/.cache/Microsoft`, and is on docker's bridge. The brain's one :443
connection (23.6.241.36, Akamai) was not identified as the collector, which
resolved to 4.150.223.110 at 19:00:48Z.

**The switch that works in this build: `ORT_DISABLE_TELEMETRY=1`, present when
onnxruntime is imported.** The API call alone and the variable set after the
import stop nothing.

## What is set now (review/857)

- `ort_quiet.load_onnxruntime()`, byte-identical in `brain/src/brain/` and
  `perception/src/perception/` (neither package depends on the other): sets the
  variable, imports, makes the API call; a WARNING if onnxruntime came first.
- Import sites, all through it: `brain/gateway/embed.py:146` (bge-small),
  `brain/gateway_voice/vad.py:217` (Silero VAD), `perception/onnx_runtimes.py:253`
  (`OrtRunner`), and `tests/rules/test_612…py:204`. `tests/conftest.py` sets the
  variable before any test imports. STT (`nemo-speech`) maps no onnxruntime.
- Environment: `deploy/{brain,perception}.env.example` carry
  `ORT_DISABLE_TELEMETRY=1` (844's "onnxruntime sends nothing on Linux" corrected);
  `deploy/gx10-2/tts-qwen3-vc.service` passes `-e ORT_DISABLE_TELEMETRY=1`.
- `tests/rules/test_857_onnxruntime_telemetry_off.py`: no import outside the
  helpers (brain, mind, body, perception, console, tools, deploy, tests); the sites
  call it; the copies are equal; the variable is set BEFORE the import (a fake
  module records it at import); an earlier import is said; the env examples and
  TTS unit set it. Red on origin/main 9b4cbea0e (10 of 10), green on review/857.
- Publish: gx10-1 `brain.env` and `perception.env` get `ORT_DISABLE_TELEMETRY=1`,
  then brain and perception restart; gx10-2 pull, `daemon-reload`, restart
  `tts-qwen3-vc`. Existing stores and `/tmp/mat-debug-*.log` are left in place
  (not this task's to remove). No `personality.md` audit row changed: this is tooling and deployment, not behaviour.
