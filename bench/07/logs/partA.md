# Task 07 Part A: the units, for real — raw record

Box `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10, driver
580.173.02, CUDA 13.0, kernel 6.17.0-1032-nvidia). All of Part A ran between
**2026-09-06T01:41:14Z and 02:22:50Z**. The box's clock is UTC. No `sudo` was
used, the system Python was never installed into, and no memory fraction or
engine flag was changed.

Brief: `docs/tasks/07-phase2-box-kickoff.md` Part A. Results:
`docs/results/07-phase2-box-kickoff.md` § Part A.

## The files

| file | what |
|---|---|
| `partA/rec.sh` | the recorder every transcript below was produced with: prints the command, timestamps it, appends output and exit status |
| `partA/wait_health.sh` | 1 Hz `/health` poll reporting seconds since a given t0 |
| `partA/00-box-before.txt` | box state before anything was touched, and the two hand-started servers' command lines |
| `partA/01-linger.txt` | `loginctl show-user` before, `enable-linger`, after |
| `partA/02-install-and-env.txt` | unit install, `daemon-reload`, `show-environment`, and the three `systemd-run --user` docker-group probes |
| `partA/03-stop-handstarted.txt` | stopping the hand-started Tier A and Tier B by PID |
| `partA/04-start-tier-a.txt` | first `systemctl --user start tier-a-vllm` |
| `partA/05-start-tier-b.txt` | first `systemctl --user start tier-b-vllm` |
| `partA/06-start-tts-attempt1.txt` | first TTS start — failed, docker group |
| `partA/07-start-tts-attempt2.txt` | TTS start with edit 1 — healthy |
| `partA/08-stop-reverse.txt` | stop in reverse, with the memory released at each step |
| `partA/09-cold-start-network-down.txt` | cold chain run 1, and the verbatim nmcli refusals |
| `partA/10-cold-start-run2-memsampled.txt`, `partA/10-memfree-run2.tsv` | cold chain run 2 with a 1 Hz MemFree sampler: the CUDA-context OOM with numbers |
| `partA/11-cold-start-run3-with-fadvise.txt`, `partA/11-memfree-run3.tsv` | cold chain run 3, with the fix — **the recorded cold start** |
| `partA/12-restart-tier-a.txt` | Tier A restart, attempt 1 — annotated: its watch loop had a bug |
| `partA/13-restart-tier-a.txt` | the same restart, measured properly |
| `partA/14-final-state.txt` | the root-owned `.pt` handed back, and the state Part A leaves the box in |
| `partA/unit-diffs/*.diff` | the two unit edits, each with the failure it fixed, verbatim |
| `partA/cold-start-network-down.sh`, `cold-start-run2.sh`, `cold-start-run3.sh`, `restart-tier-a.sh` | the drivers, kept so each run can be repeated |
| `partA-network-window-done` | the marker Part B waited on |

## 1. Linger

`loginctl enable-linger ryan` **succeeded silently, with no polkit prompt and
no error** (`partA/01-linger.txt`, 01:41:34Z). `Linger=no` → `Linger=yes`, and
`/var/lib/systemd/linger/ryan` now exists. Ryan does not have to run anything.

## 2. Install, and what the user manager actually has

Three units copied to `~/.config/systemd/user/`, `daemon-reload` clean, all
three listed `disabled` (present, loadable, **not** enabled for boot — see the
open item at the end).

**There is no STT unit.** `deploy/` contains exactly three `.service` files;
the brief calls this out and it is confirmed here.

`systemctl --user show-environment` gives the manager `HOME=/home/ryan`,
`XDG_RUNTIME_DIR=/run/user/1000` and a full desktop-session PATH. Neither
matters to the units: all three set their own `PATH=` and Tier A and Tier B set
`HF_HOME` and `HF_HUB_OFFLINE=1` explicitly. The venv's `ninja` (the FlashInfer
JIT suspect) was therefore never in question — **no PATH or HF-cache edit was
needed on any unit.**

The docker group was, and it was proved before the first start rather than
after (`partA/02-install-and-env.txt`):

```
$ systemd-run --user --pipe --wait --quiet id
uid=1000(ryan) gid=1000(ryan) groups=1000(ryan),4(adm),27(sudo),29(audio),30(dip),
44(video),46(plugdev),100(users),122(lpadmin),993(render)

$ systemd-run --user --pipe --wait --quiet /usr/bin/docker ps
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock

$ systemd-run --user --pipe --wait --quiet /usr/bin/sg docker -c "/usr/bin/docker ps"
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
```

No `docker` (988) in the manager's group set. `user@1000.service` has been
running since **2026-09-04 05:31:06**, which predates `usermod -aG docker ryan`
(task 02 Part G), and `systemctl --user daemon-reload` does not re-read it.
**`sg docker -c` is required, and will stay required until the user manager is
restarted** (a reboot, or `loginctl terminate-user ryan` from another account).

## 3. The hand-started servers, stopped

The two servers occupying `:8000` and `:8004` were started by hand with
`bench/01/vllm/serve.sh`, not by units, so Part A necessarily replaced them.
Their state is recorded first (`partA/00-box-before.txt`):

| | PID | port | started | flags | `/health` |
|---|---|---|---|---|---|
| Tier A | 4086353 | 8000 | Sat Sep 5 17:48:44 | `--gpu-memory-utilization 0.45`, no `--speculative-config` | 200 |
| Tier B | 1176880 | 8004 | Fri Sep 4 22:00:35 | `--gpu-memory-utilization 0.20` | 200 |

`kill 4086353; kill 1176880` at 01:42:24Z; **both gone in 5 s**, both ports free,
`free -h` 76 GiB used → 5.4 GiB used, `MemFree` 19.5 → 94.2 GB, swap 12 → 2.4 GiB,
GPU per-process table down to the desktop's 449 MiB (`partA/03-stop-handstarted.txt`).

**Recorded and deliberately not fixed:** the hand-started Tier A ran at **0.45**
(task 05 lowered it from 0.50 to make room for Fish); the unit carries **0.50**,
task 04's value. The brief forbids changing memory fractions, so the unit was
installed as drafted and the box now runs Tier A at 0.50 again.

## 4. First start of each unit

| unit | started | `/health` 200 | edits needed |
|---|---|---|---|
| `tier-a-vllm` | 01:42:42Z | **t+222 s** | **none** |
| `tier-b-vllm` | 01:46:52Z | **t+112 s** | **none** |
| `tts-qwen3-vc` | 01:49:03Z | **failed** | edit 1 |
| `tts-qwen3-vc` | 01:52:04Z | **t+37 s** | — |

Tier A got KV pool 32.95 GiB / 939,349 tokens / 14.33x; Tier B 12.52 GiB /
334,578 tokens / 20.42x. Neither log contains an `error`, `traceback`,
`out of memory` or `cuda error` line.

Tier B's `ExecStartPre` barrier is the one the brief flagged for systemd's
`$`-expansion. It is fine: `systemctl --user show tier-b-vllm -p ExecStartPre`
shows `for i in $(seq 1 600)` reaching `/bin/sh` intact — systemd expands
`$VAR`/`${VAR}`, and `$(` is not a variable reference. The loop body never
uses `$i`, exactly as the unit's own comment claims.

### The TTS failure, verbatim

```
Sep 06 01:49:03 gx10-1 systemd[3720]: Starting tts-qwen3-vc.service ...
Sep 06 01:49:03 gx10-1 docker[802790]: permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
Sep 06 01:49:03 gx10-1 sh[802801]: image faster-qwen3-tts-dgx-spark:local-u026 is missing or is not sha256:55acc9be...4a44eb; rebuild it with the git clone + docker build --build-arg FASTER_QWEN3_TTS_REF=0.2.6 recorded in the header of this unit; refusing to start
Sep 06 01:49:03 gx10-1 systemd[3720]: tts-qwen3-vc.service: Control process exited, code=exited, status=1/FAILURE
```

Note the second line: **the image-pin guard reports a missing image for what is
really a permission error**, because `docker image inspect` fails either way.
The image is present and matches the pin under `sg docker`.

**Edit 1** (`partA/unit-diffs/tts-qwen3-vc.edit1-docker-group.diff`): wrap all
four docker `Exec` lines in `sg docker -c "..."`, the same wrapper
`bench/06/engines/qwen3_tts_fq2/serve.sh` uses. Not `SupplementaryGroups=`,
which is a system-unit directive and needs root. Nothing else touched.

## 5. Stop in reverse

`partA/08-stop-reverse.txt`, 01:53:36Z. `tts-qwen3-vc` **1 s**, `tier-b-vllm`
**3 s**, `tier-a-vllm` **6 s**; all three `inactive`, all three ports free, the
`--rm` container gone. `MemFree` 3.5 → 11.8 → 39.2 → 99.6 GB across the three
stops; `free -h` 96 GiB used → 4.7 GiB; GPU per-process table back to the
desktop alone. Everything each engine held was released.

## 6. The network could not be taken down

`partA/09-cold-start-network-down.txt`, 01:54:53Z. All three unprivileged
`nmcli` calls were refused, verbatim:

```
$ nmcli device disconnect enP7s7
Error: Device 'enP7s7' (/org/freedesktop/NetworkManager/Devices/4) disconnecting failed: This device is not active
Error: not all devices disconnected.
[exit 6]

$ nmcli device disconnect wlP9s9
Error: Timeout 10 sec expired.
[exit 3]

$ nmcli radio wifi off
Error: failed to set Wi-Fi radio: Not authorized to perform this operation
[exit 1]
```

`enP7s7` has **no carrier** and was `unavailable` all session — nothing is
plugged into the GX10's Ethernet, so there was never an Ethernet link to take
down. `wlP9s9` stayed `connected` to `Trogdor6G` at `10.0.0.44`; the disconnect
timed out waiting for a polkit authentication that a non-interactive session
cannot answer, and the radio switch was refused outright. Immediately after,
`ping 1.1.1.1` answered (0 % loss, 14.5 ms avg) and `getent hosts
huggingface.co` resolved — **proof that the network was up, so every cold start
below ran WITH THE NETWORK UP.** That is a real gap in the brief's question and
Ryan is the one who can close it (see the open items).

The network was never actually changed. `partA-network-window-done` was created
at 02:01:27Z all the same, because Part B was waiting on it.

## 7. The cold start of the chain

**One command started all three**: `systemctl --user start tier-a-vllm
tier-b-vllm tts-qwen3-vc`, with ordering left entirely to `After=` and to the
units' own `/health` `ExecStartPre` barriers. **It chained correctly in all
three runs** — no manual sequencing was needed at any point.

| | run 1 (01:55:05Z) | run 2 (02:02:48Z) | **run 3 (02:11:28Z), with the fix** |
|---|---|---|---|
| tier-a `/health` 200 | t+180 s | t+188 s | **t+178 s** |
| tier-b `/health` 200 | t+285 s | t+293 s | **t+274 s** |
| tts `/health` 200 | t+345 s | t+369 s | **t+310 s** |
| **total** | **345 s** | **369 s** | **310 s** |
| tts `NRestarts` | 1 | 2 | **0** |

Own time per engine in run 3: Tier A 178 s, Tier B 96 s after its barrier
cleared, TTS 36 s after its barrier cleared. The whole spread between the runs
is the TTS crash-and-retry below; the three engines themselves are stable to a
few seconds.

### The CUDA-context OOM, and the second edit

The TTS container died in run 1 once and in run 2 **twice in a row**, always at
the same place — creating its CUDA primary context:

```
File ".../transformers/modeling_utils.py", line 6090, in caching_allocator_warmup
  device_memory = torch_accelerator_module.mem_get_info(index)[0]
File ".../torch/cuda/memory.py", line 863, in mem_get_info
  return torch.cuda.cudart().cudaMemGetInfo(device)
torch.AcceleratorError: CUDA error: out of memory
Returning 2 (CUDA_ERROR_OUT_OF_MEMORY) from cuDevicePrimaryCtxRetain
```

Run 2 was sampled at 1 Hz with `bench/05/engines/fish_omni/memsample.sh`
(`partA/10-memfree-run2.tsv`), which is the number the brief asks for:

| attempt | started | died / ready | **MemFree at the fork** | MemAvailable | result |
|---|---|---|---|---|---|
| 1 | 02:07:41 | 02:07:46 | **1.06–1.37 GiB** | 26.5–26.6 GiB | OOM |
| 2 | 02:08:02 | 02:08:05 | **1.31–1.51 GiB** | 26.6–26.8 GiB | OOM |
| 3 | 02:08:21 | 02:08:56 | **2.57 GiB** | 27.00 GiB | ready, 35 s |

MemAvailable never moved. This is **task 04 Finding 6 and `bench/05` §6 for the
third time on this box**: CUDA's free figure on GB10 follows `MemFree`, and
~26 GiB of reclaimable page cache — Tier A's and Tier B's checkpoints, just
read — is not available to a new CUDA context.

`Restart=on-failure` does recover it (it did, both times), but only by retrying
until the kernel happens to have evicted enough, at 15 s plus a full model load
per attempt, with no guarantee of convergence. **Edit 2**
(`partA/unit-diffs/tts-qwen3-vc.edit2-cuda-context-oom.diff`) is one
`-`-prefixed `ExecStartPre`, **last** in the chain so it runs in the seconds
before `docker run` rather than before the ~100 s Tier B barrier that would
refill the cache:

```
ExecStartPre=-/usr/bin/python3 /home/ryan/Repos/Hexapod/deploy/drop-pagecache.py
```

`deploy/drop-pagecache.py` is byte-identical (sha256
`5e05262578c12dfab352a1473f84e87d45b1418497f0d805e4f49f7d04989095`) to
`bench/05/engines/fish_omni/drop_pagecache.py`, the script that established the
mechanism in task 05. It is copied into `deploy/` rather than referenced in
`bench/`, because `bench/` is a measurement record and a deployed unit must not
depend on it. It imports `os` and nothing else and installs nothing.

What it did in run 3, from the journal:

```
Sep 06 02:16:02 gx10-1 python3[827179]: fadvise DONTNEED on 25 files, 66.3 GiB of file
Sep 06 02:16:02 gx10-1 python3[827179]: MemFree  1.0 -> 27.7 GiB
Sep 06 02:16:02 gx10-1 python3[827179]: Cached   28.2 -> 1.5 GiB
Sep 06 02:16:02 gx10-1 systemd[3720]: Started tts-qwen3-vc.service ...
```

One second of `posix_fadvise`, and the container's context was created on the
first attempt: `NRestarts=0`, 35 s later `/health` 200.

## 8. Restarting Tier A under a live Tier B and TTS

`systemctl --user restart tier-a-vllm` at **02:17:39Z**, with Tier B (MainPID
825360, up since 02:14:26) and the TTS container (MainPID 827207, up since
02:16:02) live. `partA/13-restart-tier-a.txt` — and see the annotation at the
end of `partA/12-restart-tier-a.txt`, whose watch loop sampled `:8000` in the
same second the command was issued, before systemd had stopped the old process,
and broke at t+0. That file's "AFTER" section is meaningless; the restart it
issued is the one measured in 13. **No second restart was performed.**

- **Tier A** was away for **191 s** — `/health` 000 from the first sample at
  t+55 s to t+189 s, 200 again at **t+191 s**. New MainPID 828526.
- **Tier B and the TTS engine answered `/health` 200 on all 68 samples across
  the whole window**, 2 s apart. Neither moved: same MainPID, `NRestarts=0`,
  and `journalctl --user -u tier-b-vllm --since 02:17:30` returns
  **`-- No entries --`** — Tier B did not log a single line while Tier A was
  gone. The whole Tier B server log contains **0** error/traceback/OOM lines.
- **`Requires=` did not take TTS down**, as the unit intends: TTS requires
  `tier-b-vllm.service`, and `tier-b-vllm.service` ships its
  `Requires=tier-a-vllm.service` commented out, so nothing links TTS to Tier A.
- Both survivors still *serve*, not merely answer `/health`: a completion on
  `:8004` returned `Hi there! How can I help you` (`system_fingerprint
  vllm-0.28.0-14e2c910`) and `:8013/v1/models` returned `ref_voice`.
- **Tier B's KV pool did not change, and that is task 02's stale pool.** Its
  log's last sizing line is still the one it wrote at **02:15:45**, against the
  *old* Tier A:
  `Available KV cache memory: 11.33 GiB` / `GPU KV cache size: 303,104 tokens,
  Maximum concurrency for 16,384 tokens per request: 18.50x`. vLLM profiles
  once, at start; a process that is not restarted never re-profiles. Benign at
  these fractions — 18.50x is still far above the 8 concurrent sequences the
  workload needs — but it is exactly the reason to prefer stopping both and
  starting them in order.
- The **new** Tier A profiled with Tier B (~21 GiB) and the TTS container
  (~5.6 GiB) already resident and got the **largest** pool of the session:
  `Available KV cache memory: 34.23 GiB`, `976,213 tokens`, `14.90x`, from
  `Free memory on device (80.77/121.63 GiB) on startup. Desired GPU memory
  utilization is (0.5, 60.81 GiB)`. A `gpu-memory-utilization` fraction is a
  fraction of the 121.63 GiB **total**, and what is subtracted from it is the
  engine's *own* consumption — so a co-resident engine does not shrink it, as
  long as there is enough free device memory to satisfy the allocation at all.
  Task 02's collision was the case where there was not.

## 9. The state Part A leaves the box in

`partA/14-final-state.txt`, 02:22:50Z. All three units `active (running)`,
`NRestarts=0`, all three `/health` **200**:

| unit | MainPID | engine PID (nvidia-smi) | port | started | GPU |
|---|---|---|---|---|---|
| `tier-a-vllm.service` | **828526** | 828857 | 8000 | 02:17:41Z | 58,579 MiB |
| `tier-b-vllm.service` | **825360** | 825695 | 8004 | 02:14:26Z | 20,912 MiB |
| `tts-qwen3-vc.service` | **827207** | 827254 | 8013 | 02:16:02Z | 5,605 MiB |

```
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi       101Gi       1.0Gi       278Mi        20Gi        20Gi
Swap:           15Gi       3.1Gi        12Gi

MemFree 1,059,136 kB (1.01 GiB)   MemAvailable 21,032,064 kB (20.06 GiB)
Cached 21,253,116 kB (20.27 GiB)  SwapFree 13,491,232 kB (12.87 GiB)
```

85,096 MiB = 83.1 GiB of the 121.63 GiB unified pool is committed to the three
engines, plus 630 MiB of desktop. **`MemFree` is 1.0 GiB**: that is the steady
state with all three up, and it is exactly why the fadvise `ExecStartPre`
exists — anything else on this box that needs a *new* CUDA context has to make
its own room first.

Network unchanged from before Part A: `wlP9s9` connected to `Trogdor6G` at
`10.0.0.44`, wifi radio on, `enP7s7` still `unavailable`.

The root-owned speaker embedding the unit's header warned about did appear —
`deploy/tts-qwen3-vc/speakers/ref_voice.pt`, root:root, 37,045 B, the same size
task 06 recorded — and ownership was handed back with a throwaway `alpine:3`
container, the way task 06 did it. sha256
`00fa8b552d54822b99216e6424cb42601891e02758de2e7d122b59cb0058be63`.

## 10. Open items

1. **The cold start with the network down was not measured** — every
   unprivileged way to take the interfaces down was refused (§6). Ryan can
   settle it with `sudo nmcli device disconnect wlP9s9` (or by unplugging), or
   by granting the polkit action; the engines set `HF_HUB_OFFLINE=1` and
   `TRANSFORMERS_OFFLINE=1` and their revisions are pinned, so there is no
   reason to expect a difference — but it has not been shown.
2. **The units are installed but `disabled`.** They do not start at boot.
   `systemctl --user enable tier-a-vllm tier-b-vllm tts-qwen3-vc` would change
   that; whether the box should bring the three engines up on every boot is
   Ryan's call, so Part A did not make it.
3. **`sg docker` is a workaround with an expiry.** The moment the user manager
   is restarted with the docker group (a reboot), the wrapper is unnecessary.
   Re-run the three probes in §2 before removing it.
4. **`deploy/models.md` still says every unit is a draft that has never been
   started.** That is now false; the file is shared with Part C's work and was
   left to whoever reconciles it.
5. **Tier A is back at 0.50**, where the box had been running it at 0.45 since
   task 05. Nothing in Part A was allowed to change a fraction. If 0.45 is the
   intended standing value, the unit is the place to change it, with a reason.
6. **`StandardOutput=append:` writes into `bench/01/logs/` and
   `bench/02/logs/`**, which are task 01's and task 02's measurement records.
   It works, and Part A did not change it because nothing failed, but a
   deployed unit logging into a bench tree is worth a decision.
