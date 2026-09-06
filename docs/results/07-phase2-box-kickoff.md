# Task 07 results: Phase 2 box kickoff

Brief: `docs/tasks/07-phase2-box-kickoff.md`. Box `gx10-1` (DGX OS, Ubuntu
24.04 arm64, NVIDIA GB10), 2026-09-06. Raw output, scripts and logs are under
`bench/07/`; `bench/07/README.md` says how to reproduce each part.

Three parts ran in parallel, each written by the agent that did it. The Part A
and Part B sections below are placeholders for their authors to fill.
**Append to your own section; do not rewrite someone else's.**

**How this file came to exist, recorded because it was not done correctly.**
The Part C agent created it at **01:58:46 UTC**. Its brief said to poll for
60 s up to 20 minutes and only then create the file; it in fact waited about
seven minutes, having misread a background-poll completion notification (the
poll's output file read as empty at that moment) as the 20-minute window
expiring. The later "APPEARED after 3 min" from that poll was it detecting
Part C's own file, not Part A's. No content was lost: the write was guarded by
an existence check in the same shell invocation, and the check did not fire —
the file genuinely did not exist at 01:58:46. But Part A had not yet had the
full window the brief gave it. **Resolved in the review pass: nothing was
lost.** No competing copy of this file was ever written — a search of the box
finds exactly two `07-phase2-box-kickoff*` files, this one and the brief. Part A
found this file and filled its own section in place, as did Part B, so this is
the single reconciled copy; each part's full raw record is at
`bench/07/logs/partA.md`, `bench/07/partB/`, `bench/07/logs/partC.md`. None of
the Part C measurements below are affected by this.

## Part A: the units

Written by the Part A agent, 2026-09-06, 01:41:14–02:22:50 UTC. Full raw record:
**`bench/07/logs/partA.md`**; transcripts, unit diffs and drivers in
`bench/07/logs/partA/`. No `sudo`, no system-Python install, no memory fraction
and no engine flag was changed.

**The short version.** All three units now run under systemd, and the chain
starts from **one** `systemctl --user start` with the units' own `/health`
barriers doing the ordering: **310 s** from that command to the last engine's
`/health` 200 (Tier A 178 s, Tier B 274 s, TTS 310 s). Linger enabled with no
prompt. Tier A and Tier B needed **no edit at all** — they started and served on
the first attempt. The TTS unit needed **two**, both predicted by its own header
and both recorded as diffs with the failure they fixed: the user manager has no
`docker` group, and the container dies of a CUDA-context OOM unless the page
cache is dropped first. Restarting Tier A under a live chain is safe: Tier B and
the TTS engine answered 200 throughout and were never touched. **The cold start
was NOT measured with the network down** — every unprivileged `nmcli` call to
take the interfaces down was refused, verbatim below.

### Linger

`loginctl enable-linger ryan` **succeeded silently, no polkit prompt, no error**
(01:41:34Z). `Linger=no` → `Linger=yes`, `/var/lib/systemd/linger/ryan` exists.
**Ryan does not have to run anything.** (`bench/07/logs/partA/01-linger.txt`)

### Installed, and what the user manager has

Three units in `~/.config/systemd/user/`, `daemon-reload` clean, all three
listed and loadable. **There is no STT unit** — `deploy/` holds exactly three
`.service` files, as the brief says.

The suspects the brief named were checked before starting anything rather than
after. `HOME` and `XDG_RUNTIME_DIR` are set in the manager; PATH and the HF
cache never mattered, because the two vLLM units set their own `Environment=PATH=`
(`tier-a-vllm.service:164`, `tier-b-vllm.service:110`) as well as `HF_HOME` and
`HF_HUB_OFFLINE=1`, and the TTS unit sets no `Environment=` at all — it calls
everything by absolute path and passes `HF_HUB_OFFLINE`/`TRANSFORMERS_OFFLINE`
to the container with `docker run -e` — so **no PATH, `ninja` or HF-cache edit
was needed on any unit**. (The raw record, `bench/07/logs/partA.md:54-55`, says
"all three units set their own `PATH=`"; that is wrong about the TTS unit and is
corrected here.) Tier B's readiness barrier
survives systemd's `$`-expansion exactly as its comment claims: `systemctl
--user show tier-b-vllm -p ExecStartPre` shows `for i in $(seq 1 600)` reaching
`/bin/sh` intact (systemd expands `$VAR`/`${VAR}`; `$(` is not a variable
reference, and the loop body never uses `$i`).

The docker group did matter (`bench/07/logs/partA/02-install-and-env.txt`):

```
$ systemd-run --user --pipe --wait --quiet id
uid=1000(ryan) gid=1000(ryan) groups=1000(ryan),4(adm),27(sudo),29(audio),30(dip),
44(video),46(plugdev),100(users),122(lpadmin),993(render)

$ systemd-run --user --pipe --wait --quiet /usr/bin/docker ps
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock

$ systemd-run --user --pipe --wait --quiet /usr/bin/sg docker -c "/usr/bin/docker ps"
CONTAINER ID   IMAGE     COMMAND   CREATED   STATUS    PORTS     NAMES
```

**The user manager has no `docker` (988).** `user@1000.service` has been running
since 2026-09-04 05:31:06, which predates `usermod -aG docker ryan` (task 02
Part G), and `daemon-reload` does not re-read a manager's group set. `sg docker
-c` is required until the manager is restarted (a reboot).

### The hand-started servers Part A had to replace

`:8000` and `:8004` were held by two servers started by hand with
`bench/01/vllm/serve.sh`, so installing the units necessarily replaced them.
Recorded first (`bench/07/logs/partA/00-box-before.txt`), then stopped by PID:

| | PID | port | started | flags | `/health` before |
|---|---|---|---|---|---|
| Tier A | 4086353 | 8000 | Sat Sep 5 17:48:44 | `--gpu-memory-utilization 0.45`, no speculator | 200 |
| Tier B | 1176880 | 8004 | Fri Sep 4 22:00:35 | `--gpu-memory-utilization 0.20` | 200 |

`kill` at 01:42:24Z, **both gone in 5 s**, both ports free, `free -h` 76 GiB
used → 5.4 GiB, `MemFree` 19.5 → 94.2 GB, swap 12 → 2.4 GiB, GPU per-process
table down to the desktop's 449 MiB. This is the one authorised change to the
tiers in this task.

**The hand-started Tier A ran at 0.45** (task 05's fallback); **the unit carries
0.50** (task 04's value) and was installed as drafted, because the brief forbids
changing memory fractions. The box therefore now runs Tier A at 0.50 again.

### First start of each unit, and the two edits

| unit | first start | `/health` 200 | edits |
|---|---|---|---|
| `tier-a-vllm` | 01:42:42Z | **t+222 s** | **none** |
| `tier-b-vllm` | 01:46:52Z | **t+112 s** | **none** |
| `tts-qwen3-vc` | 01:49:03Z | **failed** | edit 1 |
| `tts-qwen3-vc` (retry) | 01:52:04Z | **t+37 s** | — |

Tier A's KV pool 32.95 GiB / 939,349 tok / 14.33x; Tier B's 12.52 GiB /
334,578 tok / 20.42x. Neither server log has an error, traceback or OOM line.

**Edit 1 — the docker group.** `bench/07/logs/partA/unit-diffs/tts-qwen3-vc.edit1-docker-group.diff`.
The failure, verbatim:

```
Sep 06 01:49:03 gx10-1 docker[802790]: permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
Sep 06 01:49:03 gx10-1 sh[802801]: image faster-qwen3-tts-dgx-spark:local-u026 is missing or is not sha256:55acc9be...4a44eb; rebuild it with the git clone + docker build --build-arg FASTER_QWEN3_TTS_REF=0.2.6 recorded in the header of this unit; refusing to start
Sep 06 01:49:03 gx10-1 systemd[3720]: tts-qwen3-vc.service: Control process exited, code=exited, status=1/FAILURE
```

Worth keeping: **the image-pin guard reports a missing image for what is really
a permission error**, because `docker image inspect` fails either way. The image
is present and matches the pin under `sg docker`. Fix: wrap all four docker
`Exec` lines in `sg docker -c "..."`, the wrapper the bench script already uses;
not `SupplementaryGroups=`, which needs root. Nothing else touched.

**Edit 2 — the CUDA-context OOM.** `bench/07/logs/partA/unit-diffs/tts-qwen3-vc.edit2-cuda-context-oom.diff`.
Found by the cold starts, not by the first start. The TTS container died in cold
run 1 once and in run 2 **twice in a row**, always creating its primary context:

```
File ".../transformers/modeling_utils.py", line 6090, in caching_allocator_warmup
  device_memory = torch_accelerator_module.mem_get_info(index)[0]
File ".../torch/cuda/memory.py", line 863, in mem_get_info
  return torch.cuda.cudart().cudaMemGetInfo(device)
torch.AcceleratorError: CUDA error: out of memory
Returning 2 (CUDA_ERROR_OUT_OF_MEMORY) from cuDevicePrimaryCtxRetain
```

Run 2 was sampled at 1 Hz with `bench/05/engines/fish_omni/memsample.sh`
(`bench/07/logs/partA/10-memfree-run2.tsv`):

| attempt | MemFree at the fork | MemAvailable | result |
|---|---|---|---|
| 1 | **1.06–1.37 GiB** | 26.5–26.6 GiB | OOM |
| 2 | **1.31–1.51 GiB** | 26.6–26.8 GiB | OOM |
| 3 | **2.57 GiB** | 27.00 GiB | ready in 35 s |

Those ranges are transcribed from the edit-2 diff, and they describe the last
few samples before each fork rather than the whole attempt window the diff
names: re-read against `10-memfree-run2.tsv`, attempt 1 opens at 1.61 GiB
MemFree / 26.89 GiB MemAvailable and attempt 2 at 1.53 GiB before settling into
the quoted bands. The conclusion is unaffected — MemFree is one to two GiB at
every failure and 2.57 GiB at the success — but the row is a band, not a bound.

MemAvailable never moved. **Task 04 Finding 6 and `bench/05` §6, confirmed a
third time: CUDA's free figure on GB10 follows `MemFree`, and reclaimable page
cache — here ~26 GiB of the checkpoints Tier A and Tier B had just read — is not
available to a new CUDA context.** `Restart=on-failure` does recover it, but
only by retrying until the kernel evicts enough, at 15 s plus a full model load
per attempt and with no guarantee of convergence. The minimal deterministic fix
is one `-`-prefixed `ExecStartPre`, **last** in the chain so it runs seconds
before `docker run` rather than before the ~100 s Tier B barrier that would
refill the cache:

```
ExecStartPre=-/usr/bin/python3 /home/ryan/Repos/Hexapod/deploy/drop-pagecache.py
```

`deploy/drop-pagecache.py` is byte-identical (sha256
`5e05262578c12dfab352a1473f84e87d45b1418497f0d805e4f49f7d04989095`) to
`bench/05/engines/fish_omni/drop_pagecache.py`, the script that established the
mechanism in task 05; it is copied into `deploy/` because `bench/` is a
measurement record and a deployed unit must not depend on it. It imports `os`,
installs nothing, and needs no root. What it did in run 3:

```
Sep 06 02:16:02 gx10-1 python3[827179]: fadvise DONTNEED on 25 files, 66.3 GiB of file
Sep 06 02:16:02 gx10-1 python3[827179]: MemFree  1.0 -> 27.7 GiB
Sep 06 02:16:02 gx10-1 python3[827179]: Cached   28.2 -> 1.5 GiB
```

One second of `posix_fadvise`, and the context was created first try.

### The cold start of the chain

**One command started all three** — `systemctl --user start tier-a-vllm
tier-b-vllm tts-qwen3-vc` — with ordering left entirely to `After=` and the
units' own `/health` `ExecStartPre` barriers. **It chained correctly in all
three runs; no manual sequencing was ever needed.**

| | run 1 (01:55:05Z) | run 2 (02:02:48Z) | **run 3 (02:11:28Z), with edit 2** |
|---|---|---|---|
| tier-a `/health` 200 | t+180 s | t+188 s | **t+178 s** |
| tier-b `/health` 200 | t+285 s | t+293 s | **t+274 s** |
| tts `/health` 200 | t+345 s | t+369 s | **t+310 s** |
| **total to the last 200** | **345 s** | **369 s** | **310 s** |
| tts `NRestarts` | 1 | 2 | **0** |

**Every number in this table, and every own-time figure below it, was measured
with the network UP.** The interfaces could not be taken down without
privilege; see "The network could not be taken down" below for the verbatim
refusals. The same caveat applies to the first-start table above and to the
restart timing further down.

Own time per engine in run 3: **Tier A 178 s**, **Tier B 96 s** after its
barrier cleared, **TTS 36 s** after its barrier cleared — against task 06's 34 s
cold, i.e. the same engine time to within the sampling interval, not the
identical number. The whole spread between the runs is the
crash-and-retry above; the engines themselves are stable to a few seconds.

The stop is fast and complete: reverse order took **1 s (tts) / 3 s (tier-b) /
6 s (tier-a)**, `MemFree` 3.5 → 99.6 GB, GPU back to the desktop alone
(`bench/07/logs/partA/08-stop-reverse.txt`).

### The network could not be taken down

All three unprivileged `nmcli` calls were refused
(`bench/07/logs/partA/09-cold-start-network-down.txt:60-74`). The first two ran
at 01:54:53Z and the radio switch at 01:55:04Z; the error text below is
character-identical to the log, with the recorder's own timestamp and
`[exit N]` lines removed — they were `[exit 6]`, `[exit 3]` and `[exit 1]`:

```
$ nmcli device disconnect enP7s7
Error: Device 'enP7s7' (/org/freedesktop/NetworkManager/Devices/4) disconnecting failed: This device is not active
Error: not all devices disconnected.

$ nmcli device disconnect wlP9s9
Error: Timeout 10 sec expired.

$ nmcli radio wifi off
Error: failed to set Wi-Fi radio: Not authorized to perform this operation
```

`enP7s7` has **no carrier** and was `unavailable` all session — nothing is
plugged into the GX10's Ethernet, so there was never an Ethernet link to take
down (Part B found the same). The wifi disconnect timed out waiting for a polkit
authentication a non-interactive session cannot answer; the radio switch was
refused outright. Immediately afterwards `ping 1.1.1.1` answered at 14.5 ms with
0 % loss and `getent hosts huggingface.co` resolved. **So every cold start above
ran with the network UP, and the brief's actual question — does the chain come
up with no network — is unanswered.** The whole manipulation ran inside one
detached script with an automatic restore watchdog, so the box was never left
offline and the window did not overlap Part B. **Nothing was ever actually
taken down, so nothing had to be restored** — the watchdog's own restore calls
were refused in turn (`Not authorized`, exit 1; `Timeout was reached`, exit 4),
which is harmless precisely because there was nothing to undo. The end state
was the prior state: `wlP9s9` connected to `Trogdor6G` at `10.0.0.44`, radio
on, `enP7s7` still `unavailable`. `bench/07/logs/partA-network-window-done`
records 02:01:27Z as the moment the window closed; note that the file was
rewritten later (mtime 02:27:37Z), so its own text, not its mtime, is the
evidence.

### Restarting Tier A under a live Tier B and TTS

`systemctl --user restart tier-a-vllm` at **02:17:39Z**, Tier B and the TTS
container live (`bench/07/logs/partA/13-restart-tier-a.txt`).

- **Tier A answered `/health` again at t+191 s** and came back as MainPID
  828526. The watch loop's first sample is at t+55 s, so "away 191 s" is an
  upper bound on the return, not an observation of the whole gap: :8000 was 000
  from t+55 s to t+189 s and 200 at t+191 s.
- **Tier B and TTS answered `/health` 200 on all 68 samples** taken between
  t+55 s and t+191 s, nominally 2 s apart (two of the 67 gaps stretched to 3 s
  on curl latency). Same MainPID for both, `NRestarts=0`, and `journalctl --user -u
  tier-b-vllm --since 02:17:30` returns **`-- No entries --`** — Tier B did not
  log one line while Tier A was gone. Zero error/traceback/OOM lines in its whole
  log. Both still *served* afterwards: a completion on `:8004` returned
  `Hi there! How can I help you`, and `:8013/v1/models` returned `ref_voice`.
- **`Requires=` did not take TTS down with Tier A**, as intended: TTS requires
  `tier-b-vllm.service`, and `tier-b-vllm.service` ships its
  `Requires=tier-a-vllm.service` commented out, so nothing links TTS to Tier A.
- **Tier B's KV pool did not change — task 02's stale pool, confirmed.** Its
  log's last sizing line is still the one written at 02:15:45 against the *old*
  Tier A: `Available KV cache memory: 11.33 GiB`, `GPU KV cache size: 303,104
  tokens, Maximum concurrency for 16,384 tokens per request: 18.50x`. vLLM
  profiles once at start; a process that is not restarted never re-profiles.
  Benign at these fractions (18.50x against the 8 sequences the workload needs)
  but it is the reason to prefer stopping both and starting them in order.
- The **new** Tier A profiled with Tier B (~21 GiB) and the TTS container
  (~5.6 GiB) already resident and got the **largest** pool of the session:
  **34.23 GiB / 976,213 tokens / 14.90x**, from `Free memory on device
  (80.77/121.63 GiB) on startup. Desired GPU memory utilization is (0.5,
  60.81 GiB)`. A co-resident engine does not shrink the pool, because the
  fraction is of the 121.63 GiB **total** and what is subtracted is the engine's
  *own* consumption. Task 02's collision was the case where there was not enough
  free device memory to satisfy the allocation at all — a different failure.

### The headers, and the state the box is left in

The `DRAFT — UNTESTED` block was replaced with a dated `TESTED 2026-09-06` block
on **all three** units — each passed a cold start — carrying the cold-start
number, the log path, and for the TTS unit the two edits. `deploy/` and
`~/.config/systemd/user/` were byte-identical when Part A finished.

**Amended in the review pass.** Two comment-only edits were then made in
`deploy/`: `tier-b-vllm.service` gained the network-down caveat, which it was
the only one of the three to be missing, and `tts-qwen3-vc.service`'s summary
of the OOM was corrected from "three of three cold starts" to three container
start attempts across two of the three runs, which is what its own `NRestarts`
lines four lines below already said. Neither touches a directive, so the two
trees now differ by those comments until someone runs `make units-install`.
The running units are unaffected and were not reloaded.

All three are **left running**, `active (running)`, `NRestarts=0`, `/health` 200
(`bench/07/logs/partA/14-final-state.txt`, 02:22:50Z):

| unit | MainPID | engine PID | port | started | GPU |
|---|---|---|---|---|---|
| `tier-a-vllm.service` | **828526** | 828857 | 8000 | 02:17:41Z | 58,579 MiB |
| `tier-b-vllm.service` | **825360** | 825695 | 8004 | 02:14:26Z | 20,912 MiB |
| `tts-qwen3-vc.service` | **827207** | 827254 | 8013 | 02:16:02Z | 5,605 MiB |

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi       101Gi       1.0Gi       278Mi        20Gi        20Gi
Swap:           15Gi       3.1Gi        12Gi

MemFree 1.01 GiB   MemAvailable 20.06 GiB   Cached 20.27 GiB   SwapFree 12.87 GiB
```

83.1 GiB of the 121.63 GiB unified pool is committed to the three engines, plus
630 MiB of desktop. **`MemFree` is 1.0 GiB in the steady state with all three
up** — which is precisely why edit 2 exists: anything on this box that needs a
*new* CUDA context has to make its own room first.

The root-owned speaker embedding the TTS unit's header warned about did appear
(`deploy/tts-qwen3-vc/speakers/ref_voice.pt`, root:root, 37,045 B — the same
size task 06 recorded) and ownership was handed back with a throwaway `alpine:3`
container, the way task 06 did it.

### What needs Ryan

1. **The no-network cold start is still unmeasured.** It needs `sudo nmcli
   device disconnect wlP9s9` (or the cable pulled, once there is one) or the
   polkit action granted. Both vLLM units set `HF_HUB_OFFLINE=1` and pin their
   revisions and the TTS container sets `HF_HUB_OFFLINE=1` and
   `TRANSFORMERS_OFFLINE=1`, so there is no reason to expect a difference — but
   it has not been shown.
2. **The units are installed but `disabled`** — they do not start at boot.
   *Closed 2026-09-06 (planning session's call): all three enabled — see
   "Enabled units and logging moved" below.*
   `systemctl --user enable tier-a-vllm tier-b-vllm tts-qwen3-vc` changes that.
   Whether the box should bring all three engines up on every boot is a policy
   call, so Part A did not make it.
3. **Tier A is back at 0.50**, where the box had been running at 0.45 since task
   05. Nothing here was allowed to change a fraction; if 0.45 is the intended
   standing value, the unit is where to change it, with a reason.
4. **`sg docker` has an expiry.** After the next reboot the user manager will
   have the group and the wrapper becomes unnecessary. Re-run the three probes
   above before removing it.
5. **`deploy/models.md` still says every unit is a draft that has never been
   started.** Now false; the file is shared with Part C's work and was left for
   whoever reconciles the two.
6. *Closed 2026-09-06: logging moved to `~/.local/state/hexapod/log/` and the
   bench logs restored from git — see "Enabled units and logging moved" below.*
6. **`StandardOutput=append:` writes into `bench/01/logs/` and
   `bench/02/logs/`** — task 01's and task 02's measurement records. It works,
   and nothing failed, so Part A changed nothing; but a deployed unit logging
   into a bench tree is worth a decision.

### Tier A fraction: 0.50 stands

The installed units carry the fractions they were drafted with — Tier A
`--gpu-memory-utilization 0.50`, Tier B `0.20` — and neither Part A nor the
follow-up pass below changed one: the whole deployed chain cold-starts at
**0.50 + 0.20 + the TTS container**, with `deploy/drop-pagecache.py` as the TTS
unit's last `ExecStartPre`. Run 3
(`bench/07/logs/partA/11-cold-start-run3-with-fadvise.txt`) is the measurement:
one `systemctl --user start tier-a-vllm tier-b-vllm tts-qwen3-vc`, `/health` 200
at **t+178 s** (Tier A, KV pool 32.95 GiB / 939,349 tokens / 14.33x), **t+274 s**
(Tier B) and **t+310 s** (TTS), `NRestarts=0` on all three, because the fadvise
drop turned `MemFree` **1.0 → 27.7 GiB** (`Cached` 28.2 → 1.5 GiB, 25 files /
66.3 GiB) in the second before the container forked — where runs 1 and 2 without
it forked at `MemFree` **1.06–1.51 GiB** and lost the CUDA context to
`CUDA_ERROR_OUT_OF_MEMORY` three times (`bench/07/logs/partA/10-memfree-run2.tsv`).
The steady state with all three up is `MemFree` **1.01 GiB** / `MemAvailable`
20.06 GiB, 83.1 GiB of the 121.63 GiB pool committed. **That closes the question
task 05 left open.** `docs/results/05-tts-bakeoff.md` Preconditions §
"Deviations affecting deploy" records Tier A being lowered 0.50 → 0.45 at
17:48:31 on 2026-09-05 for the Fish s2-pro bring-up and says in as many words
that *"nothing here proves 0.50 would fail with the other two levers in place;
the honest statement is that Tier A is at 0.45 now and the engine serves"* — the
levers being the page-cache reaper and the smaller context. It has now been
shown: with the page-cache drop in the unit that needs it, 0.50 does not fail,
the engine that 0.45 was bought for (Fish) is not the engine task 06 chose, and
the restarted Tier A profiling alongside a live Tier B and TTS took the largest
KV pool of the session (34.23 GiB / 976,213 tokens / 14.90x). **0.45 was a
Fish-era lever and it can be retired; 0.50 is the standing value, and it is what
both `deploy/tier-a-vllm.service` and `~/.config/systemd/user/tier-a-vllm.service`
carry.**

### Enabled units and logging moved

Written 2026-09-06, after Part A, by the session that ran it. Raw record with
every command and its output: **`bench/07/logs/partA/40-enable-and-logging.md`**.
This closes Part A's open items 2 and 6 and changes two `## Acceptance` lines.

**Enabled, 02:45:26Z.** `systemctl --user enable tier-a-vllm tier-b-vllm
tts-qwen3-vc` created three symlinks in
`~/.config/systemd/user/default.target.wants/` — the directory did not exist
before — and all three now report `enabled`. The running units were not
restarted by it. **The box was deliberately not rebooted, so what `enable`
actually buys is still unmeasured:** every start on this box, including the one
below, has been a `systemctl --user start`.

**Logging moved off the measurement record.** All three units now carry
`StandardOutput=`/`StandardError=append:%h/.local/state/hexapod/log/<unit>.log`
and, first in each chain, `ExecStartPre=/bin/mkdir -p %h/.local/state/hexapod/log`.
Tier A and Tier B were appending into `bench/01/logs/` and `bench/02/logs/`; the
TTS unit was the odd one out on `journal` and moved anyway, so all three log the
same way in the same place — the cost being that the container's stdout is no
longer in `journalctl --user -u tts-qwen3-vc`. Two things were measured before
the edit was written, and both are in the units' own comments: **`%h` expands in
a unit file** (and is refused as "not absolute" by `systemd-run -p`, so do not
test it that way), and **the `mkdir` cannot create its own log directory** —
systemd opens the stdout file before the first `ExecStartPre`, so with the
directory missing every Exec line dies with `Failed to set up standard output`
and `status=209/STDOUT`, the `mkdir` included. The directory was therefore
created out of band; the `mkdir` line is repair and documentation, not a guard.
Diffs with their reasons:
`bench/07/logs/partA/unit-diffs/{tier-a-vllm,tier-b-vllm,tts-qwen3-vc}.edit-logging.diff`.
`make units-install` did the copy, which also closed the two-comment drift the
review pass had left between `deploy/` and `~/.config/systemd/user/`: the two
trees are byte-identical again, and `systemd-analyze --user verify` on all three
exits 0.

**`bench/` restored and left clean.** Five tracked logs under `bench/02`–`bench/05`
were modified, append-only (`4,211` inserted lines, **0** deleted — checked with
`git diff --numstat` before touching them) and were restored with `git checkout`.
The two untracked files the units were actually writing,
`bench/01/logs/vllm-systemd.log` (119,071 B) and `bench/02/logs/vllm-b-systemd.log`
(91,408 B), were copied to `~/.local/state/hexapod/log/<unit>.pre-move.log` and
deleted. The live engines still held those inodes; the copies were proved
complete by comparing `stat -L /proc/<MainPID>/fd/1` against them immediately
before the stop — **119,071 = 119,071 and 91,408 = 91,408, so nothing was
written to the unlinked inodes and nothing was lost.** `git status --short
bench/01 … bench/06` is empty, before and after the run; `git status --short
bench/` shows only this task's own untracked `bench/07/`.

**Stopped in reverse and cold-started again, timed exactly like run 3**
(`bench/07/logs/partA/cold-start-run4.sh`, `41-cold-start-run4.txt`). The stop,
02:50:27Z: `tts-qwen3-vc` **6 s**, `tier-b-vllm` **3 s**, `tier-a-vllm` **3 s**;
`MemFree` 8.19 → 31.94 → 96.53 GB, all ports free, the `--rm` container gone,
the GPU per-process table back to the desktop's 449 MiB, `free -h` 102 GiB used
→ 4.7 GiB. Then one `systemctl --user start tier-a-vllm tier-b-vllm
tts-qwen3-vc` at 02:50:39Z, ordering left to the barriers as before:

| | run 3 (02:11:28Z) | **run 4 (02:50:39Z), enabled + logging moved** |
|---|---|---|
| tier-a `/health` 200 | t+178 s | **t+192 s** |
| tier-b `/health` 200 | t+274 s (96 s own) | **t+297 s (105 s own)** |
| tts `/health` 200 | t+310 s (36 s own) | **t+335 s (38 s own)** |
| **total** | **310 s** | **335 s** |
| tts `NRestarts` | 0 | **0** |

**+25 s, and it is not attributable to the change.** Tier A's six measured
starts on this box are 222 / 180 / 188 / 178 / 191 / **192** s, Tier B's own
time 112 / 105 / 105 / 96 / **105**, the TTS engine's 34–36 / **38** — run 4 is
inside every band, and the edit adds one `mkdir` and redirects a few tens of KB
of text. The chain ordered itself from one command for the fourth time, and the
TTS container got its CUDA context first try again: `41-memfree-run4.tsv` shows
`MemFree` **1.73 → 25.2 GiB** in the second before the fork, and the drop's own
output is now the third line of `~/.local/state/hexapod/log/tts-qwen3-vc.log`
rather than a journal line — the move demonstrating itself. KV pools were the
largest recorded here (Tier A 34.42 GiB / 981,674 tokens / 14.98x, profiling
alone on an empty box; Tier B 12.67 GiB / 338,890 / 20.68x).

**The state the box is in now** (02:56:19–02:56:51Z), all three `active
(running)`, `enabled`, `Result=success`, `NRestarts=0`, `/health` 200:

| unit | MainPID | engine PID | port | started | GPU |
|---|---|---|---|---|---|
| `tier-a-vllm.service` | **881698** | 882001 | 8000 | 02:50:39Z | 58,377 MiB |
| `tier-b-vllm.service` | **884817** | 885152 | 8004 | 02:53:50Z | 22,288 MiB |
| `tts-qwen3-vc.service` | **886773** | 886822 | 8013 | 02:55:38Z | 5,593 MiB |

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi       102Gi        11Gi       270Mi       8.4Gi        19Gi
Swap:           15Gi       2.6Gi        13Gi

MemFree 11.98 GiB   MemAvailable 19.22 GiB   Cached 7.58 GiB   SwapFree 13.37 GiB
```

`MemFree` is 12 GiB rather than Part A's 1.0 GiB only because the fadvise drop
ran 90 s earlier and the page cache has not refilled; the steady state is still
~1 GiB. The two vLLM MainPIDs' `fd/1` point at the new log files; the TTS
MainPID's `/proc` is root-owned because it is `/usr/bin/sg` (setuid), so its
`fd/` cannot be read as `ryan` — the file is being written regardless. Tier B
served a completion and `:8013/v1/models` returned `ref_voice`.

**Four things this leaves open**, all in the raw record's §9: the chain has
never started from an actual boot; nothing rotates
`~/.local/state/hexapod/log/*.log` and `append:` never truncates; the log
directory is now a hard precondition whose failure mode reads like a `mkdir`
bug; and the no-network cold start is still unmeasured, unchanged from Part A.

## Part B: the LAN path to the Reachy

Written by the Part B agent, 2026-09-06. Raw output, the probe script and the
endpoint inventory are under `bench/07/partB/`; `bench/07/partB/README.md` says
how to reproduce it.

**The short version.** The Reachy is on the LAN and healthy at the daemon
level: mDNS resolves it, Pollen's `reachy-mini-daemon` answers REST from the
GX10, and 60 pings over Wi-Fi lost nothing at a 7.4 ms median. But **the
rrrobot app was not running on it**, so port 8765 — the entire surface the
brief asked about — refused every connection, and the camera frame that was to
carry the throughput test did not exist. Ethernet had no carrier all session,
so there is one ping result, not two. The endpoint inventory, which was the
part that did not depend on the robot, is complete and is the durable output of
this part.

### The address, and what confirmed it

`10.0.0.43`, supplied by Ryan through the planning session on 2026-09-06 and
recorded in `bench/07/partB/reachy-address.txt`. It is also the address the
entire existing RRRobot stack is already wired to (`AGENTS.md:58`,
`brain/reachyd/config.py:102`, every `robot/*_mac.sh`), so the two agree.

Discovery confirmed it independently, which matters because it means the
address was not merely believed:

- `avahi-resolve -n reachy-mini.local` → `10.0.0.43`, and the reverse
  `avahi-resolve -a 10.0.0.43` → `reachy-mini.local`. `getent hosts
  reachy-mini.local` also returns it, so nss-mdns is wired up on this box.
  `reachy.local` does **not** resolve — the name is `reachy-mini.local`.
  (`bench/07/partB/logs/11-mdns-resolve.txt`)
- `avahi-browse -a -t -r` found it twice: as a `Workstation` record
  `reachy-mini [88:a2:9e:8d:20:f2]` → `10.0.0.43`, and as
  `_reachy-mini._tcp` → `reachy-mini.local:8000` with a TXT record that turned
  out to be the most informative thing discovered all session (below).
  (`logs/10-avahi-browse.txt:161` and `:167-171`, `:254-258`)
- ARP: `10.0.0.43` at `88:a2:9e:8d:20:f2`
  (`logs/22-neighbour-after-ping.txt`). Note for anyone repeating this — **that
  OUI is not one of the five Raspberry Pi prefixes the brief listed**
  (b8:27:eb, dc:a6:32, e4:5f:01, d8:3a:dd, 2c:cf:67), and an OUI scan of the
  subnet finds nothing (`logs/21-pi-ouis.txt` says `(none)`). Identification
  came from mDNS, not from the MAC. The subnet ARP table also has to be warmed
  first: before the pings there was no entry for .43 at all
  (`logs/20-neighbours.txt`). An OUI-only search for this robot fails twice
  over.

The TXT record on `_reachy-mini._tcp` — every key and value exactly as
advertised, reflowed onto fewer lines than `logs/10-avahi-browse.txt:255-258`
prints them — because it answers questions the source could not:

```
hostname = [reachy-mini.local]   address = [10.0.0.43]   port = [8000]
txt = ["unit_id=aa499ecc8712f9f2" "api=rest+ws" "caps=camera,mic,speaker,motion,apps"
       "manufacturer=Pollen Robotics" "model=Reachy Mini Wireless" "address=10.0.0.43"
       "ws_path=/ws/sdk" "robot_name=reachy_mini" "version=1.10.0"]
```

Also on the LAN and worth recording since the plan references them: the Mac
mini at `10.0.0.6` (`Reachys-Mac-mini.local`, SSH/SFTP/VNC advertised), which
matches `AGENTS.md:57`, and `gx10-2`, which does **not** appear in `AGENTS.md`
at all — that repo's inventory predates the second box.

### The endpoint inventory

Full inventory with `file:line` for every route: **`bench/07/partB/endpoints.md`**.
It was written from `/home/ryan/Repos/RRRobot` before any packet was sent, and
nothing there was imported or executed. Summary:

| Port | Owner | Source | State 2026-09-06 |
|---|---|---|---|
| 8765 | rrrobot debug API, stdlib `ThreadingHTTPServer` on `0.0.0.0` | `robot/src/rrrobot/debug_api.py:466`, started unconditionally at `robot/src/rrrobot/main.py:1019-1026`, port from `RRROBOT_DEBUG_API_PORT` (default 8765) | **refused** |
| 7860 | Gradio UI, only under `rrrobot --gradio` | `robot/src/rrrobot/gradio_app.py:193`, gated at `main.py:1504` | refused (expected) |
| 8000 | Pollen `reachy-mini-daemon` (`reachy_mini.daemon.app.main`) | not in this repo; run via runpy at `robot/tools/camera_override/daemon_main.py:1052` | **open, answers on the LAN** |
| 22 | sshd, user `pollen`, key `~/.ssh/reachy_robot` | `robot/README.md:199`, `robot/deploy_to_robot_mac.sh:43-46` | open (not logged into) |

Port 8765, `do_GET` only (`debug_api.py:410`), split by whether the handler can
make the robot act. **The test that decides it: a route acts if and only if its
handler reaches `_dispatch` (`debug_api.py:287`) or `_clear_emotions` (`:172`).**
Apply that same test to anything added later.

*Read-only:* `/` (endpoint list, `:416`), `/emotion/status` (`:334`),
`/movement/status` (`:297`), `/commanded_pose.json` (`:453`),
`/camera/latest.jpg` (`:216`), `/audio/events?n=` (`:315`).
There is no `/health` and no `/version`; `/` is the liveness check and
`/movement/status` is the state endpoint. The port is unauthenticated by design
(`debug_api.py:17`); the brain sends a bearer anyway
(`brain/reachyd/tools/camera.py:5-6`) and the handler ignores it.

*Acting — never called:* `/emotion/<name>` and `?hold=N` (`:375`),
`/emotion/clear` (`:435`), `/look/<direction>` (`:447`), `/stop` (`:449`).

Port 8000, from the routes the RRRobot scripts call —
*read-only:* `GET /api/apps/current-app-status` (`robot/robot_status_mac.sh:64`),
`GET /api/volume/current` (`robot/robot_volume_mac.sh:54`),
`GET /api/camera/specs` (`robot/src/rrrobot/_camera_override.py:48`), and `GET /`.
*Acting — never called:* `POST /api/apps/start-app/<app>` (`robot/start_mac.sh:68`),
`POST /api/apps/stop-current-app` (`robot/stop_mac.sh:85`),
`POST /api/volume/set` (`robot/robot_volume_mac.sh:59`).

Two corrections the live robot made to the source reading, both recorded in
`endpoints.md` §7:

1. The daemon on :8000 is **LAN-bound, not loopback-bound**. The source could
   not say — every script reaches it as `localhost` from inside an SSH session.
   It answers directly.
2. **The Pi app exposes no WebSocket at all.** Every WebSocket in `robot/` is an
   outbound client (`robot/src/rrrobot/config.py:102` reachyd, `:28` cortex
   realtime, `:655` cortex ambient — note this is a different `config.py` from
   the `brain/reachyd/config.py:102` cited in the port table above); the only other server socket it makes is a Unix socket for
   the Coral sidecar (`coral/sidecar.py:426-428`). The WebSocket that *does*
   exist belongs to the daemon and was found by mDNS, not by reading:
   `ws://10.0.0.43:8000/ws/sdk`.

### The WebSocket was found and deliberately not connected to

The brief allowed a connect-and-close that sends nothing. It was not done, and
the reason is worth stating rather than burying: `/ws/sdk` is the SDK **control
plane**, advertised in the same TXT record as `caps=…,motion,…`. Its server is
not in the RRRobot repo and `reachy_mini` is not installed on the GX10
(`ModuleNotFoundError`, checked), so there is nothing readable anywhere on this
box that establishes what the daemon does when a client attaches — in
particular whether it enables motor torque on connect, as SDK session objects
commonly do. An upgrade handshake sends no SDK message and is very probably
inert. "Very probably" is not the standard this task was given. Full reasoning
and what would make it safe: `bench/07/partB/logs/60-websocket.txt`.

Standing in for the missing 101: TCP connect to the same port and process,
median **6.28 ms**; a full HTTP request/response to the same daemon,
p50 **21.81 ms**. A handshake sits between the two.

### Ping, 60 packets at 1 Hz

`bench/07/partB/logs/30-ping-*.txt`, parsed in `31-ping-stats.txt` from the
per-reply `time=` lines.

| Interface | Replies | Loss | p50 | p95 | max | min | mean |
|---|---|---|---|---|---|---|---|
| `wlP9s9` (Wi-Fi, 10.0.0.44, SSID Trogdor6G) | 60/60 | **0 %** | **7.375 ms** | **13.740 ms** | **110.000 ms** | 3.420 ms | 9.452 ms |
| `enP7s7` (Ethernet) | — | — | — | — | — | — | — |

**The Ethernet row is empty for a physical reason.** `enP7s7` reports
`operstate=down` and `nmcli` calls it `unavailable` — no carrier, no cable
(`logs/00-context.txt`). Part A's log confirms it was in that state before its
network window and was left exactly as found, so this is not fallout from that
test. The script checks `operstate` and skips rather than emitting a
misleading failure. **This is the one number in Part B that needs Ryan: plug
the GX10's Ethernet into the LAN and re-run `probe.sh`.**

Read the Wi-Fi row honestly. Median 7.4 ms with zero loss is a healthy home
LAN, but the max of 110 ms is 15× the median — a single outlier, and it is the
shape that matters for the plan. (110.000 ms is `ping`'s own three-significant-
figure `time=` line, which is what the parser reads; `ping`'s summary line gives
the same packet as **109.618 ms**. Min and mean shift the same way, 3.42/9.452
vs 3.417/9.447. Nothing here turns on the third digit.) `REWRITE-PLAN.md` §3.2 budgets 100–150 ms
round trip for the gaze loop; one 110 ms ICMP round trip, on an idle link
carrying no video, spends that budget by itself. This is a data point for
Decision 4, not against it — it is one sample and both interfaces will be
re-measured when the USB Ethernet adapter arrives — but it is the first
measured evidence the plan has that the Wi-Fi fallback is marginal for the gaze
loop specifically. The voice and control sockets are unbothered by it.

Both gate conditions held: nothing was measured until
`bench/07/logs/partA-network-window-done` existed (Part A closed its window and
wrote that file at **02:01:27 UTC**, the timestamp inside the file itself; Part
A's window ran 01:54:53–02:01:27 UTC), and the probes ran **02:01:44–02:04:29
UTC** — the last three logs (`22-neighbour-after-ping.txt` 02:03:49,
`51-daemon-root.txt` 02:04:04, `52-http-roundtrip.txt` 02:04:29) run past the
02:02:59 that `50-http-probes.txt` alone would suggest.

### TCP connect and the read-only probes

Connects per port (`logs/40-tcp-connect.txt`) — five to each port that
answered; the two refused ports got one attempt each, because the prober breaks
out of the loop on the first exception:

| Target | Result | min / median / max |
|---|---|---|
| `10.0.0.43:8000` daemon | **open** | 1.90 / **6.28** / 8.58 ms |
| `10.0.0.43:22` sshd | open (connect only, no login) | 3.81 / 7.59 / 8.34 ms |
| `10.0.0.43:8765` rrrobot debug API | **connection refused** | — |
| `10.0.0.43:7860` Gradio | connection refused (expected) | — |

Read-only GETs, `time_connect / time_total / code / bytes`
(`logs/50-http-probes.txt` for the first three and every refusal, `logs/51-daemon-root.txt`
for `GET :8000/`; bodies truncated to 4 KB in `logs/5x-body-*.head4k`):

| Request | Result |
|---|---|
| `GET :8000/api/apps/current-app-status` | 0.0035 / 0.0177 s / **200** / 4 B — body is `null` |
| `GET :8000/api/volume/current` | 0.0061 / 0.0549 s / 200 / 61 B — `{"volume":55,"platform":"Linux","device":"Reachy Mini Audio"}` |
| `GET :8000/api/camera/specs` | 0.0064 / 0.0286 s / 200 / 843 B — model `lite`, default `R1920x1080at60fps`, plus the K and D intrinsics |
| `GET :8000/` | 0.0067 / 0.0217 s / 200 / 4112 B — "Reachy Mini Dashboard - Deprecated" |
| `GET :8765/`, `/movement/status`, `/emotion/status`, `/commanded_pose.json`, `/audio/events?n=5`, `/camera/latest.jpg` | all **curl exit 7, connection refused** |
| `GET :7860/` | curl exit 7, connection refused |

`current-app-status` returning `null` is the finding that explains every other
failure: **no app is running on the Reachy**, so the rrrobot process that owns
port 8765 does not exist. The robot is powered on and its daemon is healthy —
it is just idle. Starting it is `POST /api/apps/start-app/rrrobot`, an acting
endpoint, and was not called.

The consequence for the brief: **none of the rrrobot app's endpoints were
exercised, safe ones included.** The inventory tells us what they are and which
are safe; it does not tell us they answer. That verification is still owed and
costs one re-run of `probe.sh` once the app is up.

The three daemon responses are not nothing, though. `/api/camera/specs`
independently confirms the camera hardware the plan's §3.2 argument rests on:
sensor modes up to 3840×2592 at 30 fps with a 1920×1080 at 60 fps default,
which is consistent with the "CM4 encoder tops out at 1920 wide" constraint
recorded there.

### Throughput: not possible, three reasons

`bench/07/partB/logs/70-transfer.txt` has the detail and the failed attempt. It
is the prober's output reorganised by hand into three numbered reasons, not a
raw capture — the quoted failure line below is verbatim against that file, and
the file's own version of it drops one trailing space from what the script
prints.

1. `iperf3` is **not installed on the GX10** (`which iperf3` empty), and the Pi
   advertises no `_iperf3._tcp` and nothing on 5201 in the mDNS browse. Neither
   end has it.
2. The planned fallback — ~50 fetches of `/camera/latest.jpg` at ~200 KB each
   (`debug_api.py:265-268`) to move 10 MB — died on the refused port. Attempt
   recorded: `fetch 0: FAILED ('0 0.005245 000' exit=7)`, `fetches=0 bytes=0`.
3. The daemon that *is* up serves nothing large: its root is 4112 B and sources
   its images from huggingface.co, `/api/camera/specs` is 843 B,
   `/api/volume/current` is 61 B. There is no static-asset route on the Pi big
   enough, and guessing paths on a daemon whose route table is unreadable is
   how you hit an acting endpoint by accident.

What was measured instead, clearly labelled: 30 sequential GETs of the 4 KB
static page (`logs/52-http-roundtrip.txt`) — `time_connect` p50 7.98 / p95
11.61 / max 13.24 ms, `time_total` p50 21.81 / p95 28.12 / max 30.00 ms. That
is request latency over Wi-Fi, **not** bandwidth. **The plan's fallback
head-link throughput number remains unmeasured.** It has three routes to
existing: Ryan starts the app (then the camera method works, with the caveat
that it also prices the CM4's JPEG encoder — `debug_api.py:141-144` records
0.4–1.1 s per fetch on CM4 + Wi-Fi for a quality-85 ~480 KB encode, with no
software-vs-hardware distinction drawn in that comment);
`iperf3` gets installed on both ends; or the USB Ethernet adapter arrives and
the head link is measured where §3.2 actually intends to measure it.

### What Ryan needs to do

1. **Start the rrrobot app on the Reachy.** It is powered on and idle; the
   daemon says `null`. Everything on port 8765 is blocked on this, including
   the throughput number. Ryan's own `robot/start_mac.sh` / `start.bat` does it.
2. **Plug the GX10's Ethernet in.** `enP7s7` has had no carrier the whole task,
   so the Ethernet-vs-Wi-Fi comparison the brief asked for does not exist.
3. **Decide on `ws://10.0.0.43:8000/ws/sdk`.** Either confirm from the SDK 1.10.0
   source that attaching takes no action, or watch the robot while a handshake
   runs. Until one of those, treat it as acting-capable. It is also the socket
   the new brain will most likely speak to, so its behaviour is worth pinning
   down before the body layer is written and not after.
4. Consider `apt install iperf3` on both ends if a real head-link number is
   wanted before the USB adapter arrives.

After 1 and 2, `bash bench/07/partB/probe.sh` re-run unchanged fills in the
ping, TCP, HTTP and transfer rows without an edit. **It does not reproduce
everything quoted above.** `22-neighbour-after-ping.txt`, `51-daemon-root.txt`
and `52-http-roundtrip.txt` came from ad-hoc commands the script does not
contain, and a verbatim re-run would *overwrite* `60-websocket.txt` and
`70-transfer.txt` with the script's own generic text — which, for the
WebSocket, predates the mDNS discovery and does not name `/ws/sdk`. Copy those
five files aside, or fold the ad-hoc commands into `probe.sh`, before re-running.

### Addendum 2026-09-06: rrrobot app running

Written by the Part B re-run agent at **03:12–03:21 UTC**, after Ryan started
the rrrobot app on the Reachy. Everything below is a fresh measurement; nothing
above this heading was edited.

**The short version, and it is not the one that was expected.** Ryan did start
the app, and Pollen's daemon confirmed it — `current-app-status` went from
`null` to `{"name":"rrrobot", "state":"running"}`, first observed at ~03:13 UTC
(the 03:12:56 stamp in the log is the interface check in the same window).
Roughly two minutes later the app **exited with code 1** and the status went to
`"state":"error"`. It never reached the line that binds port 8765, so **8765
was refused for this run too**, and for the same practical result as before:
none of the app's endpoints answered, and there is still **no throughput
number**. The difference from the first run is that this time the failure is
diagnosed, with the traceback in hand, and the fix is not on the Reachy.

#### What changed procedurally

The five files the reproduction caveat above names were copied aside **before**
`probe.sh` ran, to `bench/07/partB/logs/adhoc-2026-09-06/`, with
`SHA256SUMS.txt` beside them (verified with `sha256sum -c` after the copy):

| File | sha256 |
|---|---|
| `22-neighbour-after-ping.txt` | `6496f66380a601c21a417f5261d6818d703601fb66e9583d2029d09fe722a58b` |
| `51-daemon-root.txt` | `8c1cdd259c60e1e8b6be29a12435459ca0bb8e642f17cae1e6c00044d11b587f` |
| `52-http-roundtrip.txt` | `53dca120ddbb33c6fd5fc51074961ed3018531f4178bc09fbba297440ff7cf0c` |
| `60-websocket.txt` | `5a0d493399a6c98f1b500e38df2ffb79c34016d3767e4e35c0202defdb716484` |
| `70-transfer.txt` | `6cc22a8b2501ec578d9064c3361ad102872b1b60aaf7e06d0e336e4fdf7781f2` |

`probe.sh` was read in full first and **is** read-only by construction — GETs
only, on the six `:8765` and three `:8000` routes the inventory marks read-only,
plus ICMP and bare TCP connects. No acting route is named anywhere in it and
nothing needed fixing. It was run unchanged.

After the run, three deliberate restorations and additions:

- `60-websocket.txt` was **restored** from the preserved copy (same sha256,
  `5a0d4933…`). `probe.sh` had overwritten it with its generic text, which is
  the regression the caveat above predicted: that text predates the mDNS
  discovery and does not name `/ws/sdk`. The curated version is the record.
- `22-neighbour-after-ping.txt`, `51-daemon-root.txt` and `52-http-roundtrip.txt`
  were **re-run by hand** — `probe.sh` still does not contain them — and now
  hold this run's numbers. The 2026-09-06 originals are the preserved copies.
- Three new ad-hoc logs: `53-app-status-watch.txt` (the app's state over 100 s),
  `54-cortex-reachability.txt` (why it exits), and
  `71-throughput-30x-camera.txt` (the 30-fetch throughput attempt).

`probe.sh` writes a full `5x-body-*.raw` beside each truncated body; the three
it produced were byte-identical to their `.head4k` copies and were removed, per
the convention `README.md` already states. **No JPEG is in the record** — the
camera frame never transferred, so there is nothing to keep or to commit.

#### Why port 8765 never opened

The daemon's own `error` field carries the traceback, and it is unambiguous
(`logs/5x-body-8000-app-status.head4k`, 967 B, and `logs/53-app-status-watch.txt`):

```
Process exited with code 1
  File ".../site-packages/rrrobot/audio_bridge.py", line 353, in _attempt
    await self._wait_ready()
  File ".../site-packages/rrrobot/audio_bridge.py", line 390, in _wait_ready
    raise RuntimeError(f"Audio subprocess error before ready: {evt.error}")
RuntimeError: Audio subprocess error before ready: TimeoutError: timed out
during opening handshake
```

"Opening handshake" is a WebSocket handshake, and the socket it means is the
cortex realtime link — `CORTEX_WS_URL = ws://10.0.0.26:18800/v1/realtime`
(`robot/src/rrrobot/config.py:28`). **That host is not answering.**
`logs/54-cortex-reachability.txt`: ICMP to `10.0.0.26` is 3/3 lost, and TCP
connect to `:18800` and `:18801` both hit the 5 s timeout — *timeout, not
refused*, which is exactly the shape the traceback reports. The address does
have a live ARP entry (`34:5a:60:05:fa:1a`, `logs/22-neighbour-after-ping.txt`),
so something is or recently was at that address; nothing is serving cortex on
it. That is the Mac mini the plan is replacing.

The startup order in the source explains the rest.
`await self.audio.start()` is `robot/src/rrrobot/main.py:964`;
`logger.info("Ready! Speak to me...")` is `:1014`; the debug API is constructed
and started at **`:1019-1026`**, unconditionally, on host `0.0.0.0`
(`debug_api.py:123-132`, default `host="0.0.0.0"`; `main.py:1021` passes no
host). So the bind is downstream of the audio bridge. **The app dies at :964
and never reaches :1019.** Port 8765 cannot open while cortex is unreachable —
this is a hard startup dependency, not a race, and no amount of restarting the
app on the Reachy will change it.

This is a finding the plan should keep: `REWRITE-PLAN.md` treats the brain as
replaceable, and here the *existing* app will not even expose its camera or its
movement state without the old brain host alive. The new body layer should not
inherit that ordering.

State over 100 s at 10 s intervals (`logs/53-app-status-watch.txt`,
03:17:48–03:19:29 UTC): `app_state=error` and `8765 curl_exit=7` on all ten
samples. It does not restart-loop; it exited once and stayed exited.

#### The endpoint table, with the real numbers

`probe.sh` run 03:15:11–03:16:25 UTC. `time_connect / time_total / code /
bytes`, from `logs/50-http-probes.txt`; bodies truncated to 4 KB in
`logs/5x-body-*.head4k`.

| Request | Port | Result 2026-09-06 03:16 UTC |
|---|---|---|
| `GET /` | 8765 | **curl exit 7, connection refused** — 0.0000 / 0.0049 s |
| `GET /emotion/status` | 8765 | **refused** — 0.0000 / 0.0020 s |
| `GET /movement/status` | 8765 | **refused** — 0.0000 / 0.0035 s |
| `GET /commanded_pose.json` | 8765 | **refused** — 0.0000 / 0.0045 s |
| `GET /camera/latest.jpg` | 8765 | **refused** — 0.0000 / 0.0051 s (no body, no sha256, no size) |
| `GET /audio/events?n=5` | 8765 | **refused** — 0.0000 / 0.0052 s |
| `GET /api/apps/current-app-status` | 8000 | 0.0024 / 0.0173 s / **200** / **967 B** — `state:"error"`, with the traceback above. Was 4 B (`null`) on the first run. |
| `GET /api/volume/current` | 8000 | 0.0036 / 0.0583 s / 200 / 61 B — `{"volume":55,"platform":"Linux","device":"Reachy Mini Audio"}`, unchanged |
| `GET /api/camera/specs` | 8000 | 0.0060 / 0.0207 s / 200 / 843 B — unchanged |
| `GET /` | 8000 | 0.0086 / 0.0227 s / 200 / 4112 B (`logs/51-daemon-root.txt`) |
| `GET /` | 7860 | curl exit 7, refused — expected, Gradio mode not in use |

`size_download` is 0 and `time_connect` is 0 for every 8765 row because the
connection was refused before any byte moved; the `time_total` figures are the
cost of a refused connect over Wi-Fi, not a response time. **The refusal is a
TCP RST, not a timeout** — `ConnectionRefusedError: [Errno 111]` in
`logs/40-tcp-connect.txt`, i.e. the host is up and nothing is listening, which
is what a dead app looks like.

TCP connect, five per open port (`logs/40-tcp-connect.txt`):

| Target | Result | min / median / max |
|---|---|---|
| `10.0.0.43:8000` daemon | open | 3.54 / **7.29** / 7.94 ms |
| `10.0.0.43:22` sshd | open (connect only, no login) | 3.70 / 5.71 / 6.82 ms |
| `10.0.0.43:8765` rrrobot debug API | **connection refused** | — |
| `10.0.0.43:7860` Gradio | connection refused (expected) | — |

**The verification owed by the first run is still owed.** The read-only routes
on 8765 have now been *attempted* twice and answered zero times. The inventory
in `endpoints.md` remains source-derived and unverified against a live app.

#### Throughput: still no number, and now for a fourth reason

`logs/71-throughput-30x-camera.txt`. The method the brief asked for was written
and run: 30 sequential GETs of `http://10.0.0.43:8765/camera/latest.jpg` over
Wi-Fi (`wlP9s9`), recording per-request `size_download` and `time_total`,
computing MB/s p50/p95 and the effective frame rate, and **sha256-ing every
body so that an unchanging frame would expose a cached response rather than a
real transfer**. It got one line:

```
fetch 0: FAILED  curl_w='000 0 0.000000 0.007971' curl_exit=7 stderr=''
fetches=0 — NO THROUGHPUT NUMBER.
```

`probe.sh`'s own transfer step failed the same way (`logs/70-transfer.txt`:
`fetch 0: FAILED ('0 0.002316 000' exit=7)`, `fetches=0 bytes=0`). The script is
kept as written so it produces the full table the moment 8765 answers.

So the reasons the head-link throughput number does not exist now number four:
`iperf3` on neither end; the camera fallback blocked on a refused port; the
daemon serving nothing larger than 4112 B; and now the app that owns the camera
route being unable to start without a host the plan intends to retire. **The
plan's fallback head-link throughput figure remains unmeasured.**

The stand-in, same method as the first run so the two compare directly — 30
sequential GETs of the daemon's 4112 B root page over Wi-Fi
(`logs/52-http-roundtrip.txt`, 03:21 UTC). This is **request latency, not
bandwidth**, and 4 KB over a 17 ms round trip is not a bandwidth measurement no
matter how it is divided:

| | `time_connect` p50 / p95 / max | `time_total` p50 / p95 / max |
|---|---|---|
| First run, app idle | 7.98 / 11.61 / 13.24 ms | 21.81 / 28.12 / 30.00 ms |
| This run, app exited | **4.68 / 6.47 / 6.67 ms** | **17.42 / 20.27 / 23.32 ms** |

Both runs found the Pi unloaded, so the improvement is Wi-Fi variation between
two three-minute windows, not an effect of the app. It is the same size of
swing the ping numbers show below, and nothing should be concluded from it
beyond "the link is not stable to better than a few milliseconds".

#### Ping, 60 packets at 1 Hz, beside the first run

`logs/30-ping-wlP9s9.txt` (03:15:23–03:16:22 UTC), parsed in
`logs/31-ping-stats.txt`.

| Run | Interface | Replies | Loss | p50 | p95 | max | min | mean |
|---|---|---|---|---|---|---|---|---|
| First, app idle (02:0x UTC) | `wlP9s9` | 60/60 | 0 % | 7.375 ms | 13.740 ms | **110.000 ms** | 3.420 ms | 9.452 ms |
| This, app launched-then-exited (03:15 UTC) | `wlP9s9` | 60/60 | **0 %** | **5.900 ms** | **9.764 ms** | **16.000 ms** | 2.370 ms | 6.293 ms |
| Either run | `enP7s7` (Ethernet) | — | — | — | — | — | — | — |

Zero loss both times, and this run is uniformly faster: p50 down 1.5 ms, p95
down 4.0 ms. The number that matters is the max — **16.0 ms this run against
110.0 ms the first**. One 60-packet run cannot settle which is typical; what
the pair establishes is that the 110 ms outlier is *not* a permanent property
of this link, and equally that the link can produce one. `REWRITE-PLAN.md` §3.2
budgets 100–150 ms for the gaze loop; a link whose worst ICMP sample varies
between 16 and 110 ms across two idle runs minutes apart is a link that will
occasionally spend that whole budget. The honest reading is that Wi-Fi is
*usually* comfortable and *unreliably* so, which is an argument for the wired
head link, not against it. Both these runs carried no video; neither is a
loaded measurement.

Caveat on labelling: the app had already exited when this ping started (the
watch shows `error` at 03:15:20, the ping began 03:15:23), so this row is
**not** "ping with the app running" — it is a second idle-Reachy sample. The
comparison the brief wanted, idle versus app-under-load, still does not exist.

**The Ethernet row is still empty, and still for the same physical reason.**
`enP7s7` reported `operstate=down` and `nmcli` `unavailable` throughout
(`logs/00-context.txt`, 03:15:11 UTC) — the GX10's Ethernet is unplugged.
`probe.sh` skipped it and said so rather than emitting a misleading failure
(`logs/30-ping-enP7s7.txt`). No Ethernet-vs-Wi-Fi comparison exists yet.

#### `ws://10.0.0.43:8000/ws/sdk` was not touched

Not connected to, not upgraded, not named in any request. The reasoning in
`logs/60-websocket.txt` stands unchanged and that file was restored verbatim
after `probe.sh` overwrote it. Nothing this run learned bears on it either way.
The decision the first run asked for is still open.

#### Also unchanged, re-confirmed this run

mDNS still resolves `reachy-mini.local` → `10.0.0.43` forward and reverse; the
`_reachy-mini._tcp` TXT record is byte-identical, still `version=1.10.0`,
`ws_path=/ws/sdk`, `caps=camera,mic,speaker,motion,apps`. The Pi-OUI scan still
returns `(none)` — `88:a2:9e:8d:20:f2` is not a Raspberry Pi prefix. Ports 22
and 8000 open, 7860 refused.

#### What Ryan needs to do, revised

1. **Bring cortex up on `10.0.0.26`, or point the app somewhere else.** This
   replaces item 1 of the previous list — starting the app is no longer the
   blocker, because starting it does not keep it alive. Either the Mac mini
   serves `ws://10.0.0.26:18800/v1/realtime` again, or the app is launched with
   `CORTEX_WS_URL` overridden. Until then port 8765 cannot open, and with it the
   camera frame, the throughput number and the six read-only routes stay
   unverified.
2. **Plug the GX10's Ethernet in.** Unchanged and still outstanding.
3. **Decide on `ws://10.0.0.43:8000/ws/sdk`.** Unchanged and still outstanding.
4. **`apt install iperf3` on both ends** is now the *only* route to a head-link
   throughput number that does not depend on the old brain host being alive. It
   is worth doing on that basis alone.

Reproduction is unchanged from the caveat above, with one addition: copy the
five ad-hoc files aside first (`logs/adhoc-2026-09-06/` holds the 2026-09-06
set with hashes), and be aware that `53-app-status-watch.txt`,
`54-cortex-reachability.txt` and `71-throughput-30x-camera.txt` are also ad-hoc
and not written by `probe.sh`.

## Part C: the skeleton

The repository now has the `REWRITE-PLAN.md` section 4 layout at its top
level, one `uv` project per Python package, a test tree that runs, and a
`deploy/models.lock` in which every model file the three units load carries a
real sha256 — including the Tier A and Tier B weights, whose hashes tasks 01
and 02 left "not recorded".

Raw record: `bench/07/logs/partC.md`. Raw output: `bench/07/logs/partC/`.
Part C started, stopped, installed or edited **no unit**.

**Versions.** uv 0.12.9; Python **3.12.14** (uv's managed CPython, chosen by
`requires-python = ">=3.12,<3.13"`, not the system 3.12.3); pytest 9.1.1;
ruff 0.16.6; kernel 6.17.0-1032-nvidia aarch64. Nothing was installed into
the system Python.

### C.1 The skeleton

```
brain/  mind/  perception/  body/          uv projects: pyproject.toml + src/<name>/__init__.py
console/README.md  base/README.md          README only — not Python
base/{firmware,ros2_ws,sim}/               .gitkeep only
prompts/                                   README only
tests/{golden,replay,rules,contract,sim}/  .gitkeep + a README each
tests/conftest.py  tests/test_import_smoke.py
pyproject.toml     uv workspace root       Makefile     uv.lock (committed)
```

Each package's `__init__.py` carries `__version__ = "0.0.0"` and a docstring
naming its section 4 role; each has a README repeating it. `console/` and
`base/` got a README instead of a `pyproject.toml` because section 4 does not
make them Python — `console/` is "the SPA, fed by the brain's API and event
stream", and `base/` is a Teensy PlatformIO project, a colcon workspace and
MuJoCo/Isaac Lab assets. Neither is a workspace member; both READMEs name the
contract they answer to. The root is a virtual root (`[tool.uv] package =
false`) owning `[tool.uv.workspace]`, the dev group and the pytest/ruff config.

`uv sync` at the root: **0.73 s**, one `.venv`, all four members built and
installed editable, plus pytest and ruff. `uv.lock` (149 lines) is committed —
it is the pin. `.venv/`, `.pytest_cache/`, `.ruff_cache/`, `*.egg-info/`,
`build/`, `dist/` appended to `.gitignore` (`.venv/` was already there from an
earlier commit; Part C added the other five and the comment block).

```
$ uv run pytest
....                                                                     [100%]
4 passed in 0.00s        exit=0
```

**Four tests, not zero, and that is the point.** A genuinely empty run exits
**5** (`NO_TESTS_COLLECTED`), which `make`, CI and any future boot script read
as a failure; swallowing that in the Makefile would hide the day the suite
really stops collecting. So the tree carries exactly one file,
`tests/test_import_smoke.py`, parametrised over the four packages, asserting
`import <name>`, `__version__` and the section-4 docstring. That is a stronger
claim than zero tests — the packages exist, are empty, *and* are importable
from one `uv sync` — and pytest exits 0 honestly.

`conftest.py` has no fixtures yet and one option, `--replay-root`, defaulting
to `/home/ryan/corpora/rrrobot`: where the RRRobot corpora are wanted per the
brief's "Ryan's parts", and deliberately not in git.

### C.2 `deploy/models.lock`

**Judgement call: `models.md` is not machine-parseable, so a manifest block
was added to it.** The table's "Files + sha256" cells are English sentences
and the table names snapshots, not files; a regex over that would produce a
wrong lock the first time someone rewrote a sentence. `models.md` now has a
fenced ```json block under **"Machine-readable manifest (source of truth for
`models.lock`)"**, and `deploy/gen-models-lock.py` (stdlib only) reads it. The
block holds only human decisions — repo, revision, which directory each unit
points at, the hashes earlier tasks recorded, which group is optional.
Everything else is derived from the disk. The generator scans the prose for
64-hex strings and refuses to run unless every hash the block calls "recorded"
also appears there, so the two halves of `models.md` cannot silently drift.

Paths, read from the units rather than assumed: Tier A and Tier B name no path
— they set `HF_HOME=/home/ryan/.cache/huggingface` and pass `--revision`, so
vLLM resolves `$HF_HOME/hub/models--<org>--<name>/snapshots/<revision>/`. The
TTS unit bind-mounts that cache read-only at `/hf` and names the snapshot path
outright, and bind-mounts `deploy/tts-qwen3-vc/` at `/config` and `/voices`.
The lock records the snapshot path the unit opens *and* the resolved blob.

**The hashing run.** `sha256sum`, one pass per file: **49 files,
38,014,422,061 B = 35.40 GiB, 19.80 s wall = 1.92 GB/s** — that is the
write-back run, the one that produced the hashes
(`bench/07/logs/partC/gen-models-lock.txt:62`). The lock now on disk was written
by a later regeneration and its own header line records that run's 18.31 s /
2.08 GB/s, so a reader grepping `deploy/models.lock` will find a third figure
for the same work. Page cache partly
warm; no `drop_caches` (no sudo on this box).

The four hashes tasks 05 and 06 had recorded all **verified unchanged**: the
TTS base weights, the row 3b tokeniser weights, `voice.wav`, `run_server.py`.

Computed for the first time, and written into `models.md` citing task 07:

| file | size B | sha256 | wall |
|---|---|---|---|
| `tier-a/model.safetensors` | 22,568,192,096 | `c473512c70eace07e2256fe9fd76596ac03e3295bee7d54cfb72676416afcc05` | **10.12 s** |
| `tier-a/model_mtp.safetensors` | 849,400,392 | `1d8268aa85ace093a561e3e7b63b9d390dac1cd55a90cd55b5ec509c3c9da9fe` | 0.53 s |
| `tier-b/model.safetensors-00001-of-00002.safetensors` | 5,329,398,688 | `26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61` | **3.56 s** |
| `tier-b/model.safetensors-00002-of-00002.safetensors` | 3,990,429,408 | `cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188` | **2.69 s** |
| `tts-base/speech_tokenizer/model.safetensors` | 682,293,092 | `836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258` | 0.38 s |
| `tts-config/voices.json` | 349 | `2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef` | 0.00 s |

Tier A + Tier B weights alone: 30.49 GiB in **16.90 s**.

**Two independent confirmations.** (1) Hugging Face names LFS blobs by their
sha256, and every one of the seven large weight files' computed hash is
identical to the filename of the blob its snapshot symlink points at — an
end-to-end agreement with what the Hub served, obtained offline. (2) A second
full pass after the write-back re-read every byte and reported `verified` for
all ten now-recorded hashes and no mismatch (35.40 GiB in **18.82 s**;
`bench/07/logs/partC/gen-models-lock-reverify.txt:56`). The same run printed
`new` for the other 39 files, which had no prior recorded hash to check against
— "none `new`" applies to the ten, not to the run.

**A finding, from hashing every file rather than the two the manifest named.**
The TTS *base* checkpoint contains `speech_tokenizer/model.safetensors` at
682,293,092 B with sha256 `836b7b35…571258` — **byte-identical to row 3b's
standalone `Qwen/Qwen3-TTS-Tokenizer-12Hz` weights**. That is a fact about the
bytes, not the loader: it explains how the container builds a 12 Hz tokeniser
"from defaults inside the base checkpoint" without being pointed at row 3b,
and it means the standalone repo duplicates a file the unit already has. It
still does not prove which the container opens, so row 3b stays locked as
`opt` — a miss warns, it does not fail the boot check. Recorded as a task 07
addendum in `models.md`'s row 3b note; `models.md` open item 1 is closed, and
open item 2 (the two missing licences) deliberately is not — Part C did not
read model cards to invent a licence nobody recorded.

**The lock.** 73 lines: 24 comments, **49 file lines** (43 `req`, 6 `opt`),
tab-separated `path, sha256, size, req, label, rel, blob`.

| label | files | req | what |
|---|---|---|---|
| `tier-a` | 13 | req | `unsloth/Qwen3.8-27B-NVFP4` @ `57926ba…` |
| `tier-b` | 14 | req | `Qwen/Qwen3.5-4B` @ `851bf6e…` |
| `tts-base` | 13 | req | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @ `fd4b254…` |
| `tts-tokenizer` | 6 | **opt** | `Qwen/Qwen3-TTS-Tokenizer-12Hz` @ `7dd38ad…`, row 3b |
| `tts-config` | 3 | req | `voice.wav`, `voices.json`, `run_server.py` |

`voices.json` is locked `req` with a hash on purpose: `models.md` treats it as
part of the engine's identity, so a silent edit to `chunk_size` or `seed`
should be visible — the cost is that a deliberate change must regenerate the
lock in the same commit. `deploy/tts-qwen3-vc/speakers/` is *not* locked: the
server writes `ref_voice.pt` there at runtime (it appeared during Part A's TTS
start), and locking a runtime artefact would fail the check on every first boot.

*Every* file in each snapshot is locked, not only the weights: a missing
config or tokenizer file breaks a start just as surely, and covering all of
them costs 0.06 s. `deploy/tts-qwen3-vc/speakers/` is excluded — written at
runtime. **The local Docker image is deliberately not in the lock**: it is not
a file on a path, so no `sha256sum` line could check it, and
`deploy/tts-qwen3-vc.service` already has an `ExecStartPre` that refuses to
start unless the tag resolves to the recorded image id. The lock's header says
so, rather than leaving it looking forgotten.

**`deploy/check-models.sh`.** Size + existence by default — that is what
actually goes wrong to an HF cache (deleted snapshot, dangling symlink,
truncated download) and it costs milliseconds, so a unit can afford it every
start. `--full` re-hashes.

```
$ deploy/check-models.sh
check-models: 49/49 files OK (size only), 35.40 GiB, 0.06 s, lock=/home/ryan/Repos/Hexapod/deploy/models.lock
exit=0
$ deploy/check-models.sh --full
check-models: 49/49 files OK (size + sha256), 35.40 GiB, 23.49 s, lock=/home/ryan/Repos/Hexapod/deploy/models.lock
exit=0
```

Miss path, tested against a tampered **copy** of the lock in scratch (no real
file touched), one clean case of each class:

```
$ deploy/check-models.sh --lock $SCRATCH/miss.lock
check-models: FAIL: tier-a/model.safetensors: missing
check-models: FAIL:   path: …/snapshots/57926ba…/model.safetensors.MOVED
check-models: FAIL: tier-b/model.safetensors-00002-of-00002.safetensors: wrong size: expected 3990429409 B, found 3990429408 B
check-models: WARN: tts-tokenizer/model.safetensors: missing
check-models: 46/49 files OK (size only), 13.75 GiB, 0.05 s, lock=$SCRATCH/miss.lock
check-models: 1 optional file(s) missing -- not a failure
check-models: FAIL: 2 required file(s) bad. The units in deploy/ will
check-models: FAIL: not load what was measured. Do not start them.
exit=1

$ deploy/check-models.sh --full --lock $SCRATCH/miss.lock
… the same two, plus the hash case size-only cannot see:
check-models: FAIL: tts-base/model.safetensors: sha256 mismatch: expected 0000…0000, found 38fc7fc5…cb857c
exit=1

$ deploy/check-models.sh --lock $SCRATCH/opt-only.lock   # only opt files moved
check-models: 6 optional file(s) missing -- not a failure           exit=0
$ deploy/check-models.sh --lock /nonexistent/models.lock
check-models: FAIL: lock file not readable: …                       exit=2
```

Exit 0 all good, 1 a required file bad, 2 the lock itself unusable. A dangling
symlink is reported as one, naming the blob it points at.

### C.3 `Makefile`

```
$ make test              → 4 passed in 0.00s                              exit=0
$ make lint              → All checks passed!                             exit=0
  # still exit 0 today, but only after the review pass added Part A's
  # deploy/drop-pagecache.py to ruff's extend-exclude: that file landed 18 min
  # after this run and brings 7 findings, and it cannot be reformatted because
  # deploy/tts-qwen3-vc.service pins it by sha256.
$ make models-check      → 49/49 files OK (size only), 35.40 GiB, 0.06 s  exit=0
$ make models-check-full → 49/49 files OK (size + sha256), 25.12 s        exit=0
$ make -n units-install   # DRY RUN ONLY
mkdir -p /home/ryan/.config/systemd/user
cp -v deploy/*.service /home/ryan/.config/systemd/user/
systemctl --user daemon-reload
echo "Units copied to /home/ryan/.config/systemd/user. Nothing was enabled or started."
```

`units-install` was run **only** as `make -n`: Part A was installing and
debugging units by hand at that moment, and running it would have copied
drafts over Part A's fixes. The target does the copy and the reload and
nothing else — no `enable`, no `start`, no `enable-linger`. `UV ?= $(shell
command -v uv || echo $(HOME)/.local/bin/uv)`, because `uv` is in
`~/.local/bin` and not on a non-login `PATH`.

**`make lint` failed the first time, twice over, and both fixes are worth
naming.** Two `__init__.py` docstrings were single lines over 100 characters —
rewrapped. And `deploy/tts-qwen3-vc/run_server.py` produced seven findings
(import order, `open(…, 'r')`, `raise … from`, long lines). That file is
**vendored**: carried verbatim from `mARTin-B78/dgx-spark-faster-qwen3-tts`,
not baked into the image, and pinned by sha256 in `models.md` and now in
`models.lock`. Auto-fixing it would break the hash the TTS unit's provenance
rests on, so it is in ruff's `extend-exclude` with that reason written beside
it — as is `bench/`, which is the frozen measurement record.

### Judgement calls, in one place

1. **A JSON manifest block inside `models.md`** rather than a regex over its
   prose or a separate `models.toml` — one file stays the manifest, and a
   prose/block cross-check keeps them honest.
2. **Import-smoke tests instead of a zero-test run**, so `pytest` exits 0
   without teaching any caller to ignore exit 5.
3. **Every file in each snapshot is locked**, not just the weights.
4. **The Docker image is not in the lock** — not a file; the unit's own
   `ExecStartPre` is the right check.
5. **Row 3b is `opt`**, not `req`: no unit references it, and its bytes turn
   out to duplicate a file inside the base checkpoint.
6. **Size-only is the default check**, `--full` is opt-in: 0.06 s versus 25 s,
   and size catches the failures that actually occur.
7. **`console/` and `base/` are not `uv` projects**, per section 4.
8. **ruff excludes the vendored `run_server.py` and `bench/`** rather than
   reformatting pinned or frozen files.
9. **Licence cells left as "not recorded"** — Part C measured hashes, not
   licences; `models.md` open item 2 stands.
10. **`uv.lock` committed, `.venv/` not.**

## Acceptance

Written by the reconciling session on 2026-09-06, after reading all three raw
records back against this file. Where a number here differs from what a part
originally wrote, the raw log won and the correction is recorded inline in that
part's section. The corrections made are listed under "Follow-ups" below.

### The brief's four criteria

**1. "Part A recorded per unit with the diffs, the cold-start timings and the
Tier A restart result, or the exact prompt that needed Ryan." — PASS, with one
named gap.**

Per unit: Tier A and Tier B needed **no edit** and are recorded as such with
their first-start transcripts (`bench/07/logs/partA/04-start-tier-a.txt`,
`05-start-tier-b.txt`). The TTS unit needed **two**, each a diff against the
committed draft carrying the verbatim failure it fixed:
`bench/07/logs/partA/unit-diffs/tts-qwen3-vc.edit1-docker-group.diff` and
`…edit2-cuda-context-oom.diff`.

Cold-start timings: three runs of the whole chain from one `systemctl --user
start`, **345 s / 369 s / 310 s** to the last engine's `/health` 200
(`09-cold-start-network-down.txt`, `10-cold-start-run2-memsampled.txt`,
`11-cold-start-run3-with-fadvise.txt`). All three reproduce exactly against the
transcripts.

Tier A restart under a live chain: **`13-restart-tier-a.txt`**. Tier A back at
t+191 s; Tier B and TTS 200 on all 68 samples; Tier B kept the stale pool task
02 predicted.

Linger did **not** need Ryan — `loginctl enable-linger ryan` succeeded silently
with no polkit prompt (`01-linger.txt`), so the brief's "or the exact prompt"
branch does not apply to step 1.

**The gap: the no-network cold start was not run.** The brief's step 3 allows
this ("if not, record it and run the test with the network up and say so") and
it is recorded with the three verbatim `nmcli` refusals at
`bench/07/logs/partA/09-cold-start-network-down.txt:60-74` — reproduced in Part
A's section above:

```
$ nmcli device disconnect enP7s7
Error: Device 'enP7s7' (/org/freedesktop/NetworkManager/Devices/4) disconnecting failed: This device is not active
Error: not all devices disconnected.

$ nmcli device disconnect wlP9s9
Error: Timeout 10 sec expired.

$ nmcli radio wifi off
Error: failed to set Wi-Fi radio: Not authorized to perform this operation
```

So the criterion is met as the brief wrote it, and the **goal's** question 1 —
does the chain come up with no network — is still unanswered. That is Ryan's
item 3 below.

**2. "Part B recorded with the numbers that were reachable, and the Pi app's
endpoints named with their source file." — PARTIAL, and the shortfall is
physical, not methodological.**

Reachable numbers, all recorded: Wi-Fi ping 60/60 replies, 0 % loss, p50
**7.375 ms**, p95 13.740 ms, max 110.000 ms
(`bench/07/partB/logs/30-ping-wlP9s9.txt`, `31-ping-stats.txt` — recomputed
from the raw `time=` lines in this pass and they reproduce). TCP connect to
`:8000` median **6.28 ms**, `:22` 7.59 ms, `:8765` and `:7860` refused
(`40-tcp-connect.txt`). Four daemon GETs 200 with `time_total` 0.018–0.055 s
(`50-http-probes.txt`, `51-daemon-root.txt`). Thirty round trips, `time_total`
p50 21.81 ms (`52-http-roundtrip.txt`).

Endpoints named with their source file: **`bench/07/partB/endpoints.md`**, every
route with `file:line` into `/home/ryan/Repos/RRRobot`, split read-only vs
acting by a stated decidability test. Thirty of those citations were re-checked
against the RRRobot source in this pass and all thirty resolve, including the
test itself: the only call sites of `_dispatch` and `_clear_emotions` are
exactly the four routes listed as acting. This is the durable output of Part B
and it did not depend on the robot.

Three numbers the brief asked for do **not** exist, each for a recorded
physical reason:

- **Ethernet ping: not run.** `enP7s7` had no carrier the whole session,
  `operstate=down`, `nmcli` `unavailable` (`bench/07/partB/logs/00-context.txt`,
  and Part A's `09-…` log independently shows it in that state before its
  network window). Nothing is plugged in. Needs Ryan's cable.
- **The rrrobot app's endpoints: not exercised.** `GET
  :8000/api/apps/current-app-status` returned `null` — no app running on the
  Reachy — so port 8765 refused every connection. The inventory says what the
  endpoints are and which are safe; it does not say they answer. Needs Ryan to
  start the app.
- **Throughput: not possible.** `iperf3` on neither end, the camera-frame
  fallback needs port 8765, and the daemon serves nothing larger than a 4112 B
  page (`70-transfer.txt`). The plan's fallback head-link throughput number is
  still unmeasured.

**3. "Part C committed, `uv run pytest` output recorded, `check-models.sh`
output recorded." — PASS on the recording, NOT COMMITTED.**

`uv run pytest` → **4 passed, exit 0** (`bench/07/logs/partC/pytest.txt`;
re-run in this pass, same result). Deliberately four import-smoke tests rather
than zero, because a genuinely empty run exits 5 and every caller reads that as
failure — the reasoning is in Part C's section.

`deploy/check-models.sh` → **49/49 files OK, 35.40 GiB, exit 0**, and `--full`
the same over the sha256s (`bench/07/logs/partC/check-models.txt`; re-run in
this pass, exit 0 both ways). The miss paths are recorded too: exit 1 on a bad
required file, exit 0 with a WARN on a missing optional one, exit 2 on an
unreadable lock, each tested against a tampered **copy** of the lock.

Nothing is committed. Part C's brief told it not to, and this pass was told not
to either. The commit is Ryan's call; the file list and its size are in the
handoff.

**4. "`bench/07/README.md` says how to reproduce." — PASS, with one correction
already applied to Part B's section.**

`bench/07/README.md` carries a Reproduce block and a "numbers in one line each"
block for all three parts. The Part A and Part C blocks reproduce what was
done. The Part B block needed the caveat now written into Part B's section
above: `probe.sh` re-run unchanged does **not** regenerate
`22-neighbour-after-ping.txt`, `51-daemon-root.txt` or `52-http-roundtrip.txt`
(ad-hoc commands the script does not contain), and it would overwrite
`60-websocket.txt` and `70-transfer.txt` with generic text that predates the
mDNS discovery of `/ws/sdk`. Copy those five aside before re-running.

### Ryan's parts

| # | item | state |
|---|---|---|
| 1 | The Reachy's LAN address, and confirmation it is powered on | **Done.** `10.0.0.43`, `bench/07/partB/reachy-address.txt`, independently confirmed by mDNS and by ARP. Powered on and its daemon healthy — but idle. |
| 2 | `loginctl enable-linger` if it prompts | **Not needed.** It succeeded silently, no polkit prompt (`bench/07/logs/partA/01-linger.txt`). |
| 3 | The no-network cold start | **Open, needs privilege.** Every unprivileged `nmcli` was refused. It needs `sudo nmcli device disconnect wlP9s9`, or the polkit action granted, or the Wi-Fi off at the router. Both vLLM units set `HF_HUB_OFFLINE=1` and pin revisions, and the TTS container sets `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, so there is no reason to *expect* a difference — but the goal's question 1 is unanswered until it is run. |
| 4 | The GX10's Ethernet cable | **Open.** `enP7s7` has had no carrier all session. Without it there is no Ethernet-vs-Wi-Fi comparison and the marginal-gaze-budget question below stays a one-interface observation. |
| 5 | Start the rrrobot app on the Reachy | **Open.** `robot/start_mac.sh` / `start.bat`. Unblocks all of port 8765 and the camera-frame throughput fallback in one step. |
| 6 | Rule on `ws://10.0.0.43:8000/ws/sdk` | **Open, and it is a decision, not a measurement.** Part B found the path in the daemon's mDNS TXT record and deliberately did not connect: it is the SDK control plane, advertised alongside `caps=…,motion,…`, its server is not in the RRRobot repo, and `reachy_mini` is not installed on the GX10 — so nothing readable on this box establishes whether attaching enables motor torque. Either confirm from the SDK 1.10.0 source that attaching takes no action, or watch the robot while a handshake runs. It is also the socket the new `body/` layer will most likely speak, so pin it down before that code is written. |
| 7 | The RRRobot runtime data for `~/corpora/rrrobot/` | **Dropped, not needed** — REWRITE-PLAN decision 18 removed the replay corpus (planning session, 2026-09-06); nothing depends on it and `--replay-root` stays as an inert option. Original status: **Not received.** `sessions.db`, the JSONL ledgers, a day of `state/` snapshots, recorded microphone audio with transcripts. Nothing is on the box. `tests/conftest.py` already carries `--replay-root`, defaulting to `/home/ryan/corpora/rrrobot`, so the replay tree can be pointed at them the moment they land; nothing in the repo depends on them yet, and they stay out of git. This is Phase 2's test oracle and it is the longest-lead item on this list. |

### Findings for other briefs

Things this task established that belong to some other task's decision, not to
this one.

1. **The user manager has no `docker` group, and will not until a reboot.**
   `user@1000.service` has been running since 2026-09-04 05:31:06, which
   predates `usermod -aG docker ryan` in task 02 Part G, and `daemon-reload`
   does not re-read a manager's group set. Every docker `Exec` line in
   `deploy/tts-qwen3-vc.service` is therefore wrapped in `sg docker -c "..."`
   (`SupplementaryGroups=` needs root). **This wrapper has an expiry**: after
   the next reboot it is unnecessary. Re-run the three probes in
   `bench/07/logs/partA/02-install-and-env.txt` before removing it. Related
   trap, worth keeping: the unit's image-pin guard reported *"image is missing
   or is not sha256:…"* for what was really a permission error, because
   `docker image inspect` fails identically either way.

2. **A third CUDA context on this box needs the page-cache drop as an
   `ExecStartPre`.** With Tier A and Tier B up, `MemFree` is ~1 GiB and
   `MemAvailable` ~20–27 GiB, and CUDA's free figure follows `MemFree`:
   `cuDevicePrimaryCtxRetain` returned `CUDA_ERROR_OUT_OF_MEMORY` on three
   container start attempts. `Restart=on-failure` recovers, but only by
   retrying until the kernel evicts enough — 15 s plus a full model load per
   attempt, with no guarantee of convergence. One `-`-prefixed `ExecStartPre`
   running `deploy/drop-pagecache.py`, placed **last** so it fires seconds
   before the process and not before the ~100 s barrier that would refill the
   cache, took `MemFree` 1.0 → 27.7 GiB in one second and the context was
   created first try. **Any brief that adds a fourth engine — STT, the gateway,
   anything with its own context — should assume it needs the same line.** This
   is the third confirmation of the mechanism (task 04 Finding 6, `bench/05` §6,
   now task 07).

3. **Task 05's open 0.45-vs-0.50 question is answered in the affirmative for
   0.50.** Task 05 left Tier A at 0.45 and said plainly that "nothing here
   proves 0.50 would fail with the other two levers in place; testing 0.50
   costs one Tier A restart." Task 07 ran that test as a side effect: Tier A at
   **0.50** plus Tier B at 0.20 plus the TTS container are co-resident and
   healthy — 83.1 GiB of the 121.63 GiB pool committed — provided the
   page-cache drop is in the TTS unit. The restarted Tier A profiled with both
   others already resident and got the **largest** KV pool of the session,
   34.23 GiB / 976,213 tokens / 14.90x, because the fraction is of the total
   and what is subtracted is the engine's own consumption. **The box is
   currently at 0.50, where it had been running at 0.45 since task 05.** If
   0.45 is meant to be the standing value, the unit is where to change it, with
   a reason; if 0.50 is, task 05's fallback can be retired. Either way it is a
   decision someone should make on purpose rather than inherit.

4. **The units are `enabled` as of 2026-09-06T02:45:26Z, and the boot path is
   still untested.** Part A left them installed but `disabled` and called the
   policy Ryan's; the call was made in the follow-up pass — `systemctl --user
   enable tier-a-vllm tier-b-vllm tts-qwen3-vc` created the three
   `default.target.wants` symlinks and all three now report `enabled`
   (Part A § "Enabled units and logging moved";
   `bench/07/logs/partA/40-enable-and-logging.md` §1). **The box was
   deliberately not rebooted**, so what `enable` buys has still never run: every
   start measured on this box, all four cold chains included, is a `systemctl
   --user start`. It interacts with item 3 above — at boot the page cache is
   cold, so the drop should be cheap — and that too is untested.

5. **No deployed unit logs into the measurement record any more; `bench/` is
   frozen again.** Part A recorded the problem — `StandardOutput=append:` in
   `tier-a-vllm.service` and `tier-b-vllm.service` wrote into `bench/01/logs/`
   and `bench/02/logs/`, task 01's and task 02's frozen results, and that is why
   five tracked files under `bench/02`–`bench/05` showed as modified
   (append-only; 4,211 inserted lines, zero deleted) — and recommended a
   gitignored log directory. **Done in the follow-up pass**: all three units now
   write `append:%h/.local/state/hexapod/log/<unit>.log`, the third having moved
   off `journal` so that all three log the same way; the five tracked logs were
   restored with `git checkout` after `git diff --numstat` confirmed the
   append-only claim; the two untracked `*-systemd.log` files the units were
   actually writing were copied to `<unit>.pre-move.log` beside the new logs and
   deleted, with the copies proved complete against the live processes' open
   file descriptors before the stop closed them. `git status --short bench/01 …
   bench/06` is now empty and `bench/` shows only this task's own `bench/07/`.
   Two properties of the new arrangement are worth carrying forward: **`append:`
   never truncates and nothing rotates these files**, and **the directory is a
   hard precondition** — systemd opens the log file before the first
   `ExecStartPre`, so the `mkdir` each unit carries cannot create it and a
   missing directory fails every unit at `status=209/STDOUT` with the `mkdir`
   named as the culprit. Part A § "Enabled units and logging moved";
   `bench/07/logs/partA/40-enable-and-logging.md` §§2–4, 7; diffs in
   `bench/07/logs/partA/unit-diffs/*.edit-logging.diff`.

6. **The Wi-Fi link's tail is marginal for the gaze loop specifically.**
   `REWRITE-PLAN.md` §3.2 budgets 100–150 ms round trip for gaze. Sixty ICMP
   packets over Wi-Fi to the Reachy lost nothing at a 7.4 ms median, but the max
   was **110 ms** — 15× the median, on an idle link carrying no video, spending
   the whole gaze budget in one round trip. One sample is not a distribution,
   and both interfaces will be re-measured when the USB Ethernet adapter
   arrives, so this is a data point for Decision 4 and not against it. But it is
   the first measured evidence the plan has on the question. The voice and
   control sockets are unbothered by it.

7. **The Reachy daemon's `_reachy-mini._tcp` TXT record answers questions the
   source cannot**, and it is the discovery method to use, not the MAC. It
   advertises `ws_path=/ws/sdk`, `api=rest+ws`,
   `caps=camera,mic,speaker,motion,apps`, `model=Reachy Mini Wireless`,
   `version=1.10.0`, `unit_id=…`. Two consequences. First, **the Pi app itself
   exposes no WebSocket at all** — every WebSocket in `robot/` is an outbound
   client — so the socket the `body/` layer will speak to belongs to Pollen's
   daemon, and its contract is the SDK's, not RRRobot's. Second, **an OUI scan
   for this robot fails twice over**: `88:a2:9e:8d:20:f2` is not one of the five
   Raspberry Pi prefixes, and the subnet ARP table has no entry for the robot at
   all until you ping it. Any brief that says "find the Reachy" should say mDNS.

8. **`deploy/models.md` now carries real Tier A and Tier B weight hashes.**
   Tasks 01–04 left them "not recorded"; task 07 hashed the actual files the
   units load — `tier-a/model.safetensors` 22,568,192,096 B
   `c473512c…6afcc05`, `tier-b` both shards, and four more — and cross-checked
   every large weight file's hash against the Hugging Face blob filename it
   resolves to, which is an offline agreement with what the Hub served.
   `models.md` open item 1 is closed. **Open item 2 is not**: two licences are
   still "not recorded", and Part C correctly declined to read model cards and
   invent them. Any brief that needs the licence position must record it as a
   measurement.

9. **This results file was created early, and the note at the top says so.**
   The Part C agent wrote the file about seven minutes into a twenty-minute
   window it was supposed to wait out, having misread a background-poll
   notification. No content was lost — the write was guarded by an existence
   check that did not fire — and the review pass confirmed no competing copy was
   ever written anywhere on the box; Part A and Part B both found this file and
   filled their sections in place. The header note has been corrected to say
   that rather than to hedge against a copy that does not exist. It is kept
   because the process error is worth recording, not because it affects a
   number.

### Follow-ups

Ordered by who has to do something.

**Corrections already applied in this pass** (raw won in every case; each is
marked in the section it belongs to):

- Part A: the TTS own-time is 36 s *against* task 06's 34 s, not "exactly" it;
  the network was never actually taken down, so it was never "restored" and both
  restore calls were themselves refused; the `nmcli` block is character-exact
  but has the recorder's exit codes stripped, and the radio switch ran at
  01:55:04Z not 01:54:53Z; the TTS unit sets no `PATH=` (only the two vLLM units
  do); "away 191 s" is an upper bound because the watch loop's first sample is
  at t+55 s; the 68 samples are nominally 2 s apart, two gaps are 3 s; the OOM
  table's MemFree/MemAvailable bands describe the last samples before each fork,
  not the whole attempt window they name.
- Part B: the probe window ends 02:04:29 UTC, not 02:02:59 — three logs it
  quotes run past that; the gate file records **02:01:27Z**, matching Part A,
  and no raw artefact records the 02:01:38 Part B had; `gx10-2` is not in
  RRRobot's `AGENTS.md` at all; `GET :8000/` comes from `51-daemon-root.txt`,
  not `50-http-probes.txt`; five connects were made only to the ports that
  answered; the ping max is 110.000 ms as `ping`'s `time=` line prints it and
  109.618 ms in its own summary; `config.py:102` denoted two different files in
  one section; the 0.4–1.1 s per-fetch figure is a quality-85 encode with no
  software/hardware attribution in the source; `70-transfer.txt` is edited
  script output, not a raw capture; and `probe.sh` re-run unchanged does not
  reproduce five of the files quoted.
- Part C: the re-verify pass took **18.82 s**, not 24.25 s (corrected here and
  in `bench/07/logs/partC.md`), and it reported `new` for the 39 files that had
  no prior recorded hash — "none `new`" is true of the ten recorded ones only;
  `.venv/` was already in `.gitignore`, Part C added the other five entries;
  `make -n units-install` prints a fourth `echo` line; the `check-models`
  transcripts had the `, lock=<path>` suffix trimmed; `base/{firmware,ros2_ws,
  sim}/` hold `.gitkeep`, not READMEs; 19.80 s is the write-back run's figure
  and the lock's own header records 18.31 s for the regeneration that wrote it.
- `deploy/`: `tier-b-vllm.service` gained the network-down caveat that the other
  two units carry and it was missing; `tts-qwen3-vc.service`'s "three of three
  cold starts" corrected to three container start attempts across two runs, which
  its own `NRestarts` lines already said; `models.md`'s "every unit is a DRAFT
  and has never been started" replaced with the TESTED state, citing
  `bench/07/logs/partA.md`. `deploy/` and `~/.config/systemd/user/` now differ by
  those two comment blocks until `make units-install` is run; **the running units
  were not touched and not reloaded**.
- `pyproject.toml`: `deploy/drop-pagecache.py` added to ruff's `extend-exclude`.
  It arrived from Part A eighteen minutes after Part C ran `make lint`, and it
  brings seven findings, so `make lint` had been failing since. It is excluded
  rather than fixed for the same reason `run_server.py` is: it is asserted
  byte-identical to `bench/05/engines/fish_omni/drop_pagecache.py` by sha256 in
  the TTS unit's header, and reformatting it would break that. `make lint` is
  back to exit 0.
- Hygiene: session scratch paths replaced by the literal `$SCRATCH`, with a note
  saying so, in `bench/07/logs/partC/check-models.txt` and
  `bench/07/logs/partA/unit-diffs/tts-qwen3-vc.edit2-cuda-context-oom.diff`; and
  in `bench/07/logs/partA/03-stop-handstarted.txt`, where a `pgrep` output had
  captured the recording shell's own bootstrap, the two harness paths on that one
  line were replaced and the line annotated as not being a vLLM server.

**Left open, with the evidence they need:**

1. Everything in "Ryan's parts" above that is marked Open — items 3 to 7.
2. **Decide whether the engines start at boot** (`systemctl --user enable`), and
   test the chain from an actual boot rather than from a `systemctl start`.
3. **Decide Tier A's standing fraction**, 0.45 or 0.50. The box is at 0.50 now.
4. **Move the units' logs out of `bench/`** and leave the measurement record
   frozen.
5. **Remove the `sg docker` wrapper after the next reboot**, once the user
   manager has the group; re-run the three probes first.
6. **Fold Part B's ad-hoc commands into `probe.sh`**, or the next re-run loses
   the WebSocket and neighbour records.
7. **Two licences in `models.md` are still "not recorded"** (open item 2).
8. `deploy/tts-qwen3-vc/speakers/ref_voice.pt` is a runtime artefact the server
   writes on first boot. It is untracked, correctly not in `models.lock`, and
   should be gitignored rather than committed.
9. Nothing in this file is committed. See the handoff for the file list.
