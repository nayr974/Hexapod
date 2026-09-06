# Task 07, follow-up to Part A: the units enabled, and their logging moved

Box `gx10-1`, 2026-09-06, **02:45:26Z to 02:56:51Z**, UTC clock. No `sudo`. No
memory fraction and no engine flag was changed. Three things were done, in this
order: the fraction question was written up in the results file, the three units
were `enable`d, and their `StandardOutput=`/`StandardError=` were moved out of
the repo. Then the whole chain was stopped and cold-started again to prove it.

Closes Part A open items 2 and 6 (`bench/07/logs/partA.md` §10) and the two
`## Acceptance` items 4 and 5 that carried them.

Every transcript below is verbatim, produced by `partA/rec.sh` (the `$ …` line
is the command, the `--- … ---` line is when it started, `[exit N]` is its
status). Timings come from `partA/wait_health.sh`, 1 Hz, from a single `t0` —
the same instrument Part A's three cold-start runs used.

## Files this pass added

| file | what |
|---|---|
| `40-enable-and-logging.md` | this record |
| `unit-diffs/tier-a-vllm.edit-logging.diff` | the logging edit to `deploy/tier-a-vllm.service`, with its reason |
| `unit-diffs/tier-b-vllm.edit-logging.diff` | the same for `deploy/tier-b-vllm.service` |
| `unit-diffs/tts-qwen3-vc.edit-logging.diff` | the same for `deploy/tts-qwen3-vc.service` (the one that was on `journal`) |
| `cold-start-run4.sh` | the driver for the re-measured cold start; run 3's driver with `41-*` paths and a timed stop |
| `41-cold-start-run4.txt`, `41-memfree-run4.tsv`, `41-run4-driver.out`, `41-systemctl-start.txt` | its output |

`11-cold-start-run3-with-fadvise.txt` and every other Part A file are
**untouched**.

## 1. `systemctl --user enable`, 02:45:26Z

Before, all three `disabled` and `~/.config/systemd/user/default.target.wants/`
did not exist:

```
$ systemctl --user is-enabled tier-a-vllm tier-b-vllm tts-qwen3-vc
disabled
disabled
disabled

$ ls -la ~/.config/systemd/user/default.target.wants/
ls: cannot access '/home/ryan/.config/systemd/user/default.target.wants/': No such file or directory
```

The command and its verbatim output:

```
$ systemctl --user enable tier-a-vllm tier-b-vllm tts-qwen3-vc
--- 2026-09-06T02:45:26,243463561+00:00 ---
Created symlink /home/ryan/.config/systemd/user/default.target.wants/tier-a-vllm.service → /home/ryan/.config/systemd/user/tier-a-vllm.service.
Created symlink /home/ryan/.config/systemd/user/default.target.wants/tier-b-vllm.service → /home/ryan/.config/systemd/user/tier-b-vllm.service.
Created symlink /home/ryan/.config/systemd/user/default.target.wants/tts-qwen3-vc.service → /home/ryan/.config/systemd/user/tts-qwen3-vc.service.
[exit 0]
```

After:

```
$ systemctl --user is-enabled tier-a-vllm tier-b-vllm tts-qwen3-vc
enabled
enabled
enabled

$ ls -la /home/ryan/.config/systemd/user/default.target.wants/
total 8
drwxr-xr-x 2 ryan ryan 4096 Sep  6 02:45 .
drwxr-xr-x 4 ryan ryan 4096 Sep  6 02:45 ..
lrwxrwxrwx 1 ryan ryan   51 Sep  6 02:45 tier-a-vllm.service -> /home/ryan/.config/systemd/user/tier-a-vllm.service
lrwxrwxrwx 1 ryan ryan   51 Sep  6 02:45 tier-b-vllm.service -> /home/ryan/.config/systemd/user/tier-b-vllm.service
lrwxrwxrwx 1 ryan ryan   52 Sep  6 02:45 tts-qwen3-vc.service -> /home/ryan/.config/systemd/user/tts-qwen3-vc.service
```

`UnitFileState=enabled` on all three; the running units were not restarted by
this and kept their MainPIDs (828526 / 825360 / 827207 at that point).

**Not rebooted, as instructed. So the thing `enable` actually buys — the chain
coming up from an actual boot — is still unmeasured.** Linger is on
(`01-linger.txt`), the three `WantedBy=default.target` symlinks exist, and every
start ever measured on this box was a `systemctl --user start`.

## 2. Two things measured before the logging edit was written

Both probes are throwaway units, created and deleted inside this pass.

**(a) `%h` expands in a unit file, and does not in a transient one.** The
transient form was tried first and refused:

```
$ systemd-run --user --unit=hexprobe1 --wait --collect \
    -p 'StandardOutput=append:%h/.local/state/hexapod-probe/x.log' /bin/echo SPECIFIER_OK
Failed to start transient service unit: Path %h/.local/state/hexapod-probe/x.log is not absolute
rc=1
```

A real unit file with the same directive started and wrote its line:

```
$ cat ~/.config/systemd/user/hexprobe-file.service
[Service]
Type=oneshot
ExecStartPre=/bin/mkdir -p %h/.local/state/hexapod-probe4
ExecStart=/bin/echo SPECIFIER_IN_UNIT_FILE_OK
StandardOutput=append:%h/.local/state/hexapod-probe4/probe.log
StandardError=append:%h/.local/state/hexapod-probe4/probe.log

  (with the directory present)
start_rc=0
Result=success
ExecMainStatus=0
-rw-rw-r-- 1 ryan ryan 26 Sep  6 02:46 probe.log
SPECIFIER_IN_UNIT_FILE_OK
```

and after `make units-install` the manager shows the expansion on the real
units:

```
$ systemctl --user show tier-a-vllm -p ExecStartPre
ExecStartPre={ path=/bin/mkdir ; argv[]=/bin/mkdir -p /home/ryan/.local/state/hexapod/log ; … }
```

**(b) The `mkdir` ExecStartPre cannot create its own log directory.** systemd
opens the stdout file **before** it runs the first `ExecStartPre`, so with the
directory missing the very first Exec line dies — and the process that dies is
the `mkdir` that would have fixed it:

```
$ (same probe unit, directory deleted first)
Job for hexprobe-file.service failed because the control process exited with error code.
start_rc=1
Result=exit-code
ExecStartPre={ path=/bin/mkdir ; argv[]=/bin/mkdir -p /home/ryan/.local/state/hexapod-probe4 ; … status=209 }

Sep 06 02:46:24 gx10-1 (mkdir)[879882]: hexprobe-file.service: Failed to set up standard output: No such file or directory
Sep 06 02:46:24 gx10-1 systemd[3720]: hexprobe-file.service: Control process exited, code=exited, status=209/STDOUT
```

A bare `systemd-run --user -p StandardOutput=append:<missing dir>/z.log`
reproduces it as `code=exited/status=209`.

**Consequence, and it is written into all three units:** the directory was
created out of band —

```
$ mkdir -p /home/ryan/.local/state/hexapod/log        # 02:46:24Z
```

— and the `ExecStartPre=/bin/mkdir` each unit now carries is documentation plus
repair for every Exec line *after* the first, **not** a guard. If
`~/.local/state/hexapod/log` is ever deleted, all three units fail at
209/STDOUT until someone runs that `mkdir` once.

Probe units and their directories were removed; `~/.config/systemd/user/` was
left with exactly the three service files and `default.target.wants/`.

## 3. The logging edit

Identical in `deploy/` and, via `make units-install`, in
`~/.config/systemd/user/`. Three directives and the comments that named the old
destination; **nothing else** — no fraction, no engine flag, no mount, no
timeout, no image pin, no `Restart=`/`Kill*`/`OOMScoreAdjust`, no `[Unit]`
ordering.

| unit | was | now |
|---|---|---|
| `tier-a-vllm` | `append:…/bench/01/logs/vllm-systemd.log` | `append:%h/.local/state/hexapod/log/tier-a-vllm.log` |
| `tier-b-vllm` | `append:…/bench/02/logs/vllm-b-systemd.log` | `append:%h/.local/state/hexapod/log/tier-b-vllm.log` |
| `tts-qwen3-vc` | `journal` | `append:%h/.local/state/hexapod/log/tts-qwen3-vc.log` |

plus, first in each unit's chain,
`ExecStartPre=/bin/mkdir -p %h/.local/state/hexapod/log`.

The mechanism was kept where there was one (`append:`, which never truncates).
**The TTS unit is the exception and it is a real change of mechanism**: it was
never logging into `bench/`, it was on `journal`. It moves so that all three log
the same way in the same place. The cost is stated in the unit and here: the
container's stdout is no longer in `journalctl --user -u tts-qwen3-vc` — see §6,
where the page-cache drop's own output turns up in the file instead.

Diffs, each with its reason and both measurements from §2:
`unit-diffs/tier-a-vllm.edit-logging.diff`,
`unit-diffs/tier-b-vllm.edit-logging.diff`,
`unit-diffs/tts-qwen3-vc.edit-logging.diff`.
The TTS unit's five existing `ExecStartPre` comments were renumbered 1–5 → 2–6
and the two header sentences that named them by ordinal were corrected. The
page-cache drop is still **last**, which is the property Part A's edit 2 needs.

### `make units-install`, 02:48:18Z

Run so the Makefile target is exercised rather than a hand `cp`:

```
$ make units-install
--- 2026-09-06T02:48:18,300886841+00:00 ---
mkdir -p /home/ryan/.config/systemd/user
cp -v deploy/*.service /home/ryan/.config/systemd/user/
'deploy/tier-a-vllm.service' -> '/home/ryan/.config/systemd/user/tier-a-vllm.service'
'deploy/tier-b-vllm.service' -> '/home/ryan/.config/systemd/user/tier-b-vllm.service'
'deploy/tts-qwen3-vc.service' -> '/home/ryan/.config/systemd/user/tts-qwen3-vc.service'
systemctl --user daemon-reload
Units copied to /home/ryan/.config/systemd/user. Nothing was enabled or started.
[exit 0]
```

It also closed the drift the review pass left: `deploy/` and
`~/.config/systemd/user/` had differed by two comment blocks, and are now
byte-identical.

```
$ for u in tier-a-vllm tier-b-vllm tts-qwen3-vc; do diff -q deploy/$u.service ~/.config/systemd/user/$u.service && echo IDENTICAL; done
--- tier-a-vllm ---
IDENTICAL
--- tier-b-vllm ---
IDENTICAL
--- tts-qwen3-vc ---
IDENTICAL

$ systemd-analyze --user verify ~/.config/systemd/user/{tier-a-vllm,tier-b-vllm,tts-qwen3-vc}.service
verify_rc=0            (no output)
```

`systemctl --user daemon-reload` was run again explicitly at 02:50:21Z.

**Re-run once more at 02:59Z**, after each unit's dated `TESTED` block was given
its run-4 cold-start line and a sentence recording the enable and the logging
move. Comments only, no directive; the three `.edit-logging.diff` files carry
those lines too and say so; the running units were not restarted for it, and
`systemd-analyze --user verify` is still exit 0 on all three.

## 4. The bench logs the old paths had appended to, restored

State before, 02:49:30Z:

```
$ git status --short bench/01 bench/02 bench/03 bench/04 bench/05
 M bench/02/logs/vllm-a-restored.log
 M bench/02/logs/vllm-b-restored.log
 M bench/03/logs/vllm-a-step7-final.log
 M bench/04/logs/vllm-a-step7-nospec.log
 M bench/05/logs/vllm-a-step7-nospec-045.log
?? bench/01/logs/vllm-systemd.log
?? bench/02/logs/vllm-b-systemd.log
```

Five **tracked** files modified, two **untracked** files — and the untracked two
are exactly the ones the units were writing. **The modifications are
append-only**, which is what makes `git checkout` the right instrument; every
`deleted` column is zero:

```
$ git diff --numstat bench/01 … bench/05
24	0	bench/02/logs/vllm-a-restored.log
3518	0	bench/02/logs/vllm-b-restored.log
23	0	bench/03/logs/vllm-a-step7-final.log
25	0	bench/04/logs/vllm-a-step7-nospec.log
621	0	bench/05/logs/vllm-a-step7-nospec-045.log
                                     5 files changed, 4211 insertions(+)
```

Nothing held the five tracked files open. The two untracked ones were held by
the live engines, so they were copied out before being deleted:

```
$ cp -v bench/01/logs/vllm-systemd.log   ~/.local/state/hexapod/log/tier-a-vllm.pre-move.log
$ cp -v bench/02/logs/vllm-b-systemd.log ~/.local/state/hexapod/log/tier-b-vllm.pre-move.log
dbf50c1cedff78fe2454ada6edeafe4fbc7f430ecd7e51dc2c4ec68be22ccb71  tier-a-vllm.pre-move.log   (119,071 B)
3e267a546f52f8e5d6f2f84e9f940db6f018c12805aa4b8f05b555e8fe621966  tier-b-vllm.pre-move.log   ( 91,408 B)
tier-a copy identical
tier-b copy identical

$ rm -v bench/01/logs/vllm-systemd.log bench/02/logs/vllm-b-systemd.log
$ git checkout -- bench/01 bench/02 bench/03 bench/04 bench/05
$ git status --short bench/01 bench/02 bench/03 bench/04 bench/05
[end of git status output]                      <- empty
```

**The open file descriptors, and the proof nothing was lost.** Immediately after
the `rm`, Tier A (828526, 828856) and Tier B (825360, 825694) still held the
now-unlinked inodes:

```
l-wx------ 1 ryan ryan 64 /proc/828526/fd/1 -> …/bench/01/logs/vllm-systemd.log (deleted)
l-wx------ 1 ryan ryan 64 /proc/825360/fd/1 -> …/bench/02/logs/vllm-b-systemd.log (deleted)
```

They kept that fd until the stop in §5 — which is why the sizes were compared
right before it, at 02:50:21Z:

```
pid 828526 open-inode 119071 bytes   copy 119071 bytes
pid 825360 open-inode  91408 bytes   copy  91408 bytes
```

Byte-for-byte equal: the two engines wrote nothing to the unlinked inodes
between the copy and their death, so the `.pre-move.log` files are complete. The
stop closed the descriptors and no file reappeared at either bench path.

## 5. Stop in reverse, each stop timed — 02:50:27Z

`41-cold-start-run4.txt`. Part A's stop, for comparison, was 1 s / 3 s / 6 s.

| stopped | took | `MemFree` after | `MemAvailable` after |
|---|---|---|---|
| `tts-qwen3-vc` | **6 s** | 8.19 GB | 34.25 GB |
| `tier-b-vllm` | **3 s** | 31.94 GB | 58.04 GB |
| `tier-a-vllm` | **3 s** | 96.53 GB | 122.63 GB |

All three `inactive`; `ss -ltnp` on `:8000|:8004|:8013` → `ports free`; the
`--rm` container gone (`no qwen3-tts-vc container`); `nvidia-smi`'s per-process
table down to the desktop's `42621, 449 MiB`; `free -h` **102 GiB used → 4.7 GiB
used**, 92 GiB free. Everything the three engines held came back.

## 6. The cold start again, one command, timed like run 3 — t0 02:50:39Z

`bash bench/07/logs/partA/cold-start-run4.sh`, which is `cold-start-run3.sh`
with `41-*` paths and a timed stop and nothing else changed about the method:
**one** `systemctl --user start tier-a-vllm tier-b-vllm tts-qwen3-vc`, ordering
left to `After=` and the units' own `/health` `ExecStartPre` barriers, `/health`
polled at 1 Hz from a single `t0`, `MemFree` sampled at 1 Hz beside it.

```
tier-a: /health 200 on :8000 at 2026-09-06T02:53:51+00:00, t+192 s from t0
tier-b: /health 200 on :8004 at 2026-09-06T02:55:36+00:00, t+297 s from t0
tts:    /health 200 on :8013 at 2026-09-06T02:56:14+00:00, t+335 s from t0
TOTAL: 335 s
```

| | run 3 (02:11:28Z) | **run 4 (02:50:39Z), enabled + logging moved** |
|---|---|---|
| tier-a `/health` 200 | t+178 s | **t+192 s** |
| tier-b `/health` 200 | t+274 s (96 s own) | **t+297 s (105 s own)** |
| tts `/health` 200 | t+310 s (36 s own) | **t+335 s (38 s own)** |
| **total** | **310 s** | **335 s** |
| `NRestarts` | 0 / 0 / 0 | **0 / 0 / 0** |

**+25 s, and the honest reading is that it is not attributable.** Tier A's five
measured starts on this box are 222 / 180 / 188 / 178 / 191 s and this is 192 s
— inside that band. Tier B's own time has been 112 / 105 / 105 / 96 and this is
105 s. TTS's own time has been 34–36 s and this is 38 s. Nothing that changed
touches the load path: the edit adds one `mkdir` and redirects a few tens of KB
of text. The chain again ordered itself correctly from one command, and the TTS
container again got its CUDA context on the first attempt.

KV pools, from the new log files — both the largest recorded on this box. Tier
A profiled with nothing else up (`Free memory on device (114.01/121.63 GiB)`),
so this is not another co-residency datapoint; it is the same fraction on an
emptier box:

```
tier-a  Available KV cache memory: 34.42 GiB
        GPU KV cache size: 981,674 tokens, Maximum concurrency for 65,536 tokens per request: 14.98x
        Free memory on device (114.01/121.63 GiB) on startup. Desired GPU memory utilization is (0.5, 60.81 GiB).
tier-b  Available KV cache memory: 12.67 GiB
        GPU KV cache size: 338,890 tokens, Maximum concurrency for 16,384 tokens per request: 20.68x
```

**The page-cache drop still fires, and its output moved with the unit.** From
`41-memfree-run4.tsv`, the second before the container forked:

```
2026-09-06T02:55:37   MemFree  1,811,700 kB  (1.73 GiB)
2026-09-06T02:55:38   MemFree 19,579,452 kB
2026-09-06T02:55:39   MemFree 26,445,888 kB  (25.2 GiB)
```

and the lines that used to be in the journal are now the first lines of
`~/.local/state/hexapod/log/tts-qwen3-vc.log`:

```
qwen3-tts-vc
Error response from daemon: No such container: qwen3-tts-vc
fadvise DONTNEED on 25 files, 66.3 GiB of file
MemFree  1.7 -> 25.6 GiB
Cached   25.6 -> 1.8 GiB
INFO:openai_server:Loaded 1 voice(s) from /config/voices.json
```

(the first two lines are `ExecStartPre` 2, `docker rm -f`, doing its `-`-ignored
no-op). `journalctl --user -u tts-qwen3-vc` for the same window now has only
systemd's own `Started tts-qwen3-vc.service …`. That is the trade the move
makes, in one place.

## 7. Where it logged, and that bench/ stayed clean — 02:56:19Z

```
$ ls -la /home/ryan/.local/state/hexapod/log
-rw-rw-r-- 1 ryan ryan  21226 Sep  6 02:53 tier-a-vllm.log
-rw-rw-r-- 1 ryan ryan 119071 Sep  6 02:49 tier-a-vllm.pre-move.log
-rw-rw-r-- 1 ryan ryan  19059 Sep  6 02:55 tier-b-vllm.log
-rw-rw-r-- 1 ryan ryan  91408 Sep  6 02:49 tier-b-vllm.pre-move.log
-rw-rw-r-- 1 ryan ryan   2395 Sep  6 02:56 tts-qwen3-vc.log

tier-a-vllm.log   112 lines, last: (APIServer pid=881698) INFO: … "GET /health HTTP/1.1" 200 OK
tier-b-vllm.log   105 lines, last: (APIServer pid=884817) INFO: … "GET /health HTTP/1.1" 200 OK
tts-qwen3-vc.log   36 lines, last: INFO:     172.17.0.1:33514 - "GET /health HTTP/1.1" 200 OK
```

The two vLLM MainPIDs point at the new files:

```
MainPID 881698 fd1 -> /home/ryan/.local/state/hexapod/log/tier-a-vllm.log
MainPID 884817 fd1 -> /home/ryan/.local/state/hexapod/log/tier-b-vllm.log
MainPID 886773 fd1 -> [exit 1]
```

The third is not a failure: the TTS MainPID is `/usr/bin/sg`, which is setuid,
so `/proc/886773` is `root ryan` and its `fd/` is unreadable to `ryan`. The file
is being written all the same (36 lines, mtime 02:56).

And nothing new under `bench/`, before or after the run:

```
$ git status --short bench/01 bench/02 bench/03 bench/04 bench/05 bench/06
[end of git status bench/01-06 output]            <- empty

$ git status --short bench/
?? bench/07/                                      <- this task's own record tree, nothing else
```

Checked again at 02:56:50Z after the chain had been up for a minute: same. **No
bench log needed re-restoring after the stop** — the two unlinked inodes died
with their processes and nothing recreated the paths.

## 8. Final state, 02:56:19–02:56:51Z

| unit | MainPID | engine PID (nvidia-smi) | port | started | GPU | `UnitFileState` | `NRestarts` |
|---|---|---|---|---|---|---|---|
| `tier-a-vllm.service` | **881698** | 882001 | 8000 | 02:50:39Z | 58,377 MiB | enabled | 0 |
| `tier-b-vllm.service` | **884817** | 885152 | 8004 | 02:53:50Z | 22,288 MiB | enabled | 0 |
| `tts-qwen3-vc.service` | **886773** | 886822 | 8013 | 02:55:38Z | 5,593 MiB | enabled | 0 |

`Result=success` on all three.

```
$ for p in 8000 8004 8013; do curl -s -o /dev/null -w '%{http_code}' …/health; done
8000 200
8004 200
8013 200

$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi       102Gi        11Gi       270Mi       8.4Gi        19Gi
Swap:           15Gi       2.6Gi        13Gi

MemFree 12,558,388 kB (11.98 GiB)   MemAvailable 20,154,780 kB (19.22 GiB)
Cached   7,953,044 kB ( 7.58 GiB)   SwapFree 14,019,552 kB (13.37 GiB)
```

`MemFree` is 12.0 GiB rather than Part A's 1.0 GiB because the fadvise drop ran
90 s ago and the page cache has not refilled yet; it will fall back as the box
reads files. 86,258 MiB = 84.2 GiB of the 121.63 GiB pool is committed to the
three engines plus 449 MiB of desktop.

They serve, not merely answer `/health`:

```
$ curl :8004/v1/chat/completions -d '{"model":"tier-b", …}'
{"id":"chatcmpl-94d7bed03b89f975","object":"chat.completion","model":"tier-b", …}
$ curl :8013/v1/models
{"object":"list","data":[{"id":"ref_voice","object":"model","created":1686935002,"owned_by":"qwen"}]}
```

Nothing was committed. `deploy/models.md`, `bench/07/README.md` and
`docs/results/07-phase2-box-kickoff.md` were updated to match.

## 9. What is still open after this pass

1. **The chain has never started from a boot.** `enable` is done and linger is
   on, but nothing was rebooted, so the three `default.target.wants` symlinks
   are untested. At boot the page cache is cold, which should make the TTS
   unit's drop cheap — untested too.
2. **Nothing rotates `~/.local/state/hexapod/log/*.log`.** `append:` never
   truncates. Tier A wrote 119 KB over task 07's five starts, so it is slow, but
   it is unbounded and there is no `logrotate` entry, no `size=` cap, nothing.
3. **The log directory is a hard precondition** (§2b). If it is deleted, all
   three units fail at 209/STDOUT and the failure names `mkdir`, which reads as
   a `mkdir` bug rather than a missing directory. A `StateDirectory=`-style fix
   was not tried.
4. **The TTS container's stdout has left the journal** (§3, §6). If anything
   depended on `journalctl --user -u tts-qwen3-vc` carrying engine output — no
   caller in this repo does today — it now reads the file instead.
5. **The no-network cold start is still unmeasured**, unchanged from Part A: run
   4 also ran with the network up.
6. **`.pre-move.log`** — the two pre-move copies are kept in the log directory,
   not in `bench/`, deliberately: they are the tail of a running service, not a
   measurement. Delete them whenever.
