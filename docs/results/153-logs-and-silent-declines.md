# Results 153: the logs that never rotate, the decline that writes no row, and four unreachable skips

**Box:** gx10-1. **Taken:** 2026-10-10 00:3xZ → 02:xxZ. **Brief:**
`docs/tasks/153-logs-and-silent-declines.md` (items A and B); **item C was
ruled in mid-task** by the orchestrating session and is recorded here with
them.

**THE SPLIT THIS SESSION WORKED UNDER.** Everything below was *built*; the
live parts — installing the user timer, the first hand-driven rotation, any
truncation of a live file, the gated perception restart, the engine-stopped
replay arm and the push — are **Ryan's**, and the exact commands are in § A.6.
Nothing in `~/.local/state/hexapod/log/` was written, truncated, moved or
rotated by this session; `logrotate` was never pointed at a live path.

---

## In three sentences

Rotating the logs will **copy** `brain.log` (557.5 MiB) and `perception.log`
(255.0 MiB) aside and `truncate()` them **in place**, which keeps the fd
systemd opened at unit start valid, so the brain and perception keep writing
with no signal and no restart — and **no live reader breaks, because the live
tree has none**: every programmatic reader of those two paths is under
`bench/`, and what does break is a class of hand-run command (whole-file
`grep -c`, `tail -n +N` from a remembered line number, and anything that takes
the first line as the record's epoch), measured below. The low-fire decline now
writes the same `sev_call` row the motion decline writes, through the same
writer, carrying `trigger='lowmotion'` and the gate's own sub-threshold motion
number — **the process running right now has declined 76 low-fires and written
0 rows for them.** And four `live` tests that have been reporting *"Tier A is
not answering"* about a port nothing has served since task 28 now read the port
out of the engine's own argv: two of them **pass for the first time**, one skips
on the engine's own `400`, and one is a named opt-in because it evicts a
prefix-cache block on the robot's engine.

---

## A. THE LOGS

### A.1 What was read first

**The units' `StandardOutput`/`StandardError`, and an instrument fault in the
brief's own instruction.** The brief asks for these lines *"as `systemctl
--user show` reports them"*, and **`systemctl show` cannot report them**:

```
$ systemctl --user show brain.service -p StandardOutput -p StandardError
StandardOutput=append
StandardError=append
$ systemctl --user show perception.service -p StandardOutput -p StandardError
StandardOutput=append
StandardError=append
```

systemd normalises `append:<path>` to the bare verb `append` and **no property
in either unit's 287-line `show` output carries the path** (`grep hexapod/log`
over the whole output returns only the two `ExecStartPre` `mkdir` lines). So
`show` is the wrong instrument for this question and `cat` is the right one:

```
$ systemctl --user cat brain.service      | grep -n 'Standard\(Output\|Error\)'
427:StandardOutput=append:%h/.local/state/hexapod/log/brain.log
428:StandardError=append:%h/.local/state/hexapod/log/brain.log
$ systemctl --user cat perception.service | grep -n 'Standard\(Output\|Error\)'
244:StandardOutput=append:%h/.local/state/hexapod/log/perception.log
245:StandardError=append:%h/.local/state/hexapod/log/perception.log
```

**Those line numbers are `cat`'s, not the files'**, and the difference is a
trap worth naming: `systemctl cat` prepends a `# /path/to/unit` header line, so
every number is one high. The installed files read `:243-244` (perception) and
`:426-427` (brain), and **the repo's `deploy/` copies have drifted from the
installed ones**: `deploy/perception.service:256-257` against the installed
`:243-244`. The brief cites `perception.service:243-244` and the orchestrating
prompt cites `deploy/perception.service:256-257`; **both are right, about
different files.** `deploy/brain.service:426-427` and the installed
`brain.service:426-427` agree.

**The fd is held, and it is `O_APPEND`.** Not inferred — read from the live
processes:

| pid | unit | fd 1 | fd 2 | `fdinfo` flags |
|---|---|---|---|---|
| 2553393 | brain (started 2026-10-09 23:22:35 UTC) | → `brain.log` | → `brain.log` | `0402001` |
| 2691971 | perception (started 2026-10-10 00:28:41 UTC) | → `perception.log` | → `perception.log` | `0402001` |

`0402001` = `O_WRONLY|O_APPEND|O_LARGEFILE`. The `O_APPEND` bit is load-bearing
and is why the usual `copytruncate` sparse-hole warning does **not** apply here
(§ A.4).

**Is there a user `logrotate` timer?** No.
`systemctl --user list-timers --all` lists **two** timers
(`launchpadlib-cache-clean.timer`, `snap.firmware-updater.firmware-notifier.timer`)
and neither is a rotation; `systemctl --user list-unit-files | grep -i logrotate`
is **empty**; `~/.config/logrotate/` **does not exist**. The *system*
`logrotate.timer` is `enabled`, runs as root, and does not touch `$HOME`.
`logrotate 3.21.0` at `/usr/sbin/logrotate`. `loginctl show-user ryan -p
Linger` → **`Linger=yes`**, so a `--user` timer survives logout (checked, not
assumed — without it a rotation would only happen while someone is logged in).

**The disk and the files, re-measured** (the brief's figures were dated):

| | measured 2026-10-10 00:4xZ | the brief said |
|---|---|---|
| `$HOME` (`/dev/nvme0n1p2`) | 916 G, **96 % used, 35 G free** | 37 G free |
| `brain.log` | **584,607,570 B = 557.5 MiB**, 8,208,752 lines, first stamp 2026-09-06 | 533 MB |
| `perception.log` | **267,380,754 B = 255.0 MiB**, 328,709 lines, first stamp 2026-09-12 | 251 MB |

**The growth rate, from the byte offsets of each day's first stamp** — which is
a measurement and not a division of the total by the age:

| day boundary | brain.log bytes in the day | |
|---|---|---|
| 10-06 → 10-07 | 15,426,500 | 14.71 MiB |
| 10-07 → 10-08 | 14,619,736 | 13.94 MiB |
| 10-08 → 10-09 | 13,628,721 | 13.00 MiB |
| 10-09 → 10-10 | 13,975,882 | 13.33 MiB |

**~14 MiB/day**, and `perception.log` 2026-10-09→10-10 was 2,177,930 B =
**2.08 MiB/day**. Two consequences for the brief's prose:

* the brief's `533 MB` is **not hours stale, it is about two days stale** at
  this rate (557.5 − 508 MiB would be 49 MiB ≈ 3.5 days; 557.5 − 533 MiB =
  24.5 MiB ≈ 1.8 days). Either reading of its unit puts it days behind, and
  the orchestrating prompt's *"it grew ~24 MB in the hours since"* is **not
  consistent with any measured rate on this box** — 24 MiB is 1.8 days of
  growth, and the file grew 58,510 B in the ten minutes between two `stat`
  reads in this session (8.4 MiB/day instantaneous).
* `perception.log`'s rate has **fallen**: 255.0 MiB over 28 days is 9.1
  MiB/day average against 2.08 MiB/day now.

**The other six files in `log/`, and why the config does not name them.**
`tier-a-vllm.log` 4,471,108 B, `tier-b-vllm.log` 1,063,736 B,
`tts-qwen3-vc.log` 274,856 B, `stt-nemo-speech.log` 3,045 B and two
`.pre-move.log` files — **6.0 MB in total, and every one of them last written
2026-09-06 or 2026-09-08**. Those four units moved to gx10-2
(`deploy/gx10-2/`) and nothing on this box appends to them any more, so they
are static leftovers, not a growth problem. `tier-a-vllm.log` is also the one
file in this directory that a LIVE READER opens by path
(`brain/src/brain/context/align.py:105`, `DEFAULT_TIER_A_LOG`, via
`BRAIN_TIER_A_LOG` in `deploy/brain.env.example:226`), which is a second
reason not to rotate it as a side effect of this task: it would need its own
reader check. The brief names two files and the config names two files.

### A.2 The config and the timer, as files

Three files, in the repo's `deploy/` **with an install step** (recorded choice:
`deploy/` is where every other unit on this box lives, it is reviewable and
tracked, and `~/.config/` is then a copy made by one named command rather than
the only copy of a file nothing versions).

* `deploy/logrotate-hexapod.conf` → installs to `~/.config/logrotate/hexapod.conf`
* `deploy/hexapod-logrotate.service` → `~/.config/systemd/user/`
* `deploy/hexapod-logrotate.timer` → `~/.config/systemd/user/`

The directives, with the reasoning in the files' own headers:
`copytruncate`, `daily`, `rotate 14`, `compress`, `delaycompress`,
`compresscmd /usr/bin/gzip`, `compressoptions -6`, `nodateext`, `missingok`,
`notifempty`, `nomail`, `nosharedscripts`. The timer is
`OnCalendar=*-*-* 03:30:00 UTC` (**the zone is written down**; an unzoned
`OnCalendar` is local time and this project has paid for reading a local stamp
as UTC), `Persistent=true`, `RandomizedDelaySec=300`. The service is
`Type=oneshot` with its own `--state
%h/.local/state/hexapod/logrotate.status` — `/var/lib/logrotate/status` is
root-owned and logrotate run as Ryan would refuse it — and the state file sits
**beside** `log/`, never inside the directory being rotated.

### A.3 Why `copytruncate`, driven both ways

Not argued — driven, on toy files, with an fd opened exactly as systemd opens
the units' (`O_WRONLY|O_APPEND|O_CREAT`, matching the `0402001` read above),
writing one line before the rotation and one after:

| arm | live file after | inode | the post-rotation write landed in | sparse head |
|---|---|---|---|---|
| **`copytruncate`** (the config's shape) | **exists**, 20 B | **unchanged** 285772 → 285772 | **the live file** | **no** |
| **default rename** (the control) | **gone** | n/a | **`unit.log.1`** — the *rotated* file | n/a |

**SEEN TO FAIL: the control arm loses the sink**, and loses it worse than the
usual telling. The rename does not unlink the inode, it *renames* it, so the
brain would go on appending into `brain.log.1` while `brain.log` did not exist
at all — measured: the `LINE-AFTER-ROTATION` marker was found inside
`unit.log.1` (1,041 B = 1,000 + 21 + 20) and `unit.log` was absent. No disk
would be freed either, because the bytes are still there under another name,
and the only way back is a **restart of the brain**.

The `O_APPEND` bit is why the sparse-head column reads `no`: an `O_APPEND`
write seeks to EOF before every write, so after the truncate the next line
lands at offset 0.

**Full-size, on byte-identical copies of both live files** (`sha256` of the
copy == `sha256` of the source, `2ded32a9f69bc837d1b85eae…`):

| | |
|---|---|
| `logrotate --force` over 812.5 MiB | **0.42 s** wall, 1,868 KiB max RSS |
| result | `brain.log` 0 B + `brain.log.1` 584,634,760 B; `perception.log` 0 B + `.1` 267,382,239 B |
| the `.1` copies | byte-identical to the source |

**`--force` IS REQUIRED FOR THE FIRST ROTATION, and this is not obvious.** With
a fresh `--state` file logrotate writes *"Last rotated at &lt;today&gt; 00:00"* for
every log it has never seen and then prints *"log does not need rotating (log
has already been rotated)"* — read from a real `-d` run. **An unforced first run
is a no-op** and the first real rotation would be 03:30Z the following day.

**Day 2, driven:** with content back in the live files, a second `--force`
turned the `.1` into a `.2.gz` in **4.38 s**, and the compression ratio is
measured and round-tripped rather than assumed:

| file | uncompressed | `gzip -6` | ratio | round trip |
|---|---|---|---|---|
| `brain.log` | 584,634,760 B | **22,261,259 B** | **26.26×** | `gzip -dc \| wc -c` = 584,634,760; sha256 back to the source |
| `perception.log` | 267,382,239 B | **15,099,105 B** | **17.71×** | `gzip -dc \| wc -c` = 267,382,239 |

**What this actually does to the disk, and the first rotation is not a saving.**

| moment | `log/` holds | net free change |
|---|---|---|
| now | 812.5 MiB live | — |
| **during** rotation 1 | 812.5 live + 812.5 copy | **−812.5 MiB transient** (against 35 G free: a factor of 43) |
| after rotation 1 | ~0 live + 812.5 MiB `.1` | **0** — `delaycompress` is the brief's "compress after the first" |
| after rotation 2 | ~16 MiB live + 16 MiB `.1` + **37.4 MiB** `.2.gz` | **+775 MiB freed** |
| steady state (day 15+) | live 16 + `.1` 16 + thirteen `.gz` at ~0.65 MiB/day | **~40 MiB total** |

The 775 MiB is 2 % of what is free and is not the point. **The point is that 16
MiB a day forever now has a ceiling**, and that `rotate 14` is the only thing
here that ever deletes — the 15th-oldest daily copy. **Nothing that exists
today is deleted by the first rotation**: the live files are copied aside and
truncated, and the copies stay on the box, which is the privacy rule
(`brain.log` carries transcripts; a rotated file is the same file).

**One privacy point left as Ryan's.** `copytruncate` copies with the source's
mode, which is **`0664`** today, so every rotated and compressed copy will be
world-readable. `create` cannot fix it — it is ignored under `copytruncate`.
The fix is a `chmod 600` on the **live** files *before* the first rotation,
after which every copy inherits it. It changes nothing for the units (the fd is
already open). It is in § A.6 as an optional, recommended step rather than
folded in, because tightening a mode on a live file the brain holds is a live
action and this session does not take those.

### A.4 The readers, against a truncated file

**Method, and the privacy of it.** A full copy of the live `brain.log` was made
into a `0600` file in `/dev/shm` (RAM, 53 G free — not the 96 %-full disk), that
copy was `copytruncate`d by a real `logrotate --force`, and the post-rotation
state was reconstructed by appending the real tail. **Every reading below is a
count.** No line of either log was printed, and no copy was placed under the
repo. `FULL` = 584,634,760 B / 8,209,081 lines; `TRUNC` = the same file after a
rotation plus ~2 minutes of real tail, 120,000 B / 1,248 lines.

**First, the separation the brief asks for.** A `git grep -l` for the two
paths hits **303 files** on the committed tree. Of those:

* **live tree: nothing opens either file by path.** Every hit under
  `brain/`, `perception/`, `mind/`, `body/`, `tools/`, `deploy/`, `tests/` and
  `Makefile` is a **comment, a docstring, a unit-file line or a unit-file
  assertion**. The only `open()`s of anything in `log/` are
  `brain/src/brain/context/align.py:105`
  (`DEFAULT_TIER_A_LOG = tier-a-vllm.log`) and
  `brain/src/brain/console/api.py:469` (`console-wipe.log`) — **different
  files, which this config does not rotate.**
* **`bench/`: 224 files mention a path and 22 actually OPEN one by path.
  Historical records, NOT fixed.** `bench/83/gx10-1/spans.py:35`,
  `bench/104/gx10-1/token_delta.py:49`, `bench/54/gx10-1/D3/collide54.py:161`,
  `bench/09/partD/parse_brain_log.py:2`, `bench/88/gx10-1/gist_shape.py:53`,
  `bench/22/check_engine.py:531`, `bench/18/partF7/10-log-rate.py:24`,
  `bench/28/gx10-1/partG-replay/replay_turn2.py:131` and the rest. These are
  receipts of past runs. **Nothing here was changed**: a bench artefact
  describes a reading that was taken, and editing one would be rewriting a
  record.
* **`docs/`: 33 results files and 11 task files** quote hand-run command lines.
  Those are the live readers in practice, and they are where the breakage is.

**The table.** Each class driven against both copies:

| class | representative | FULL | TRUNC | verdict |
|---|---|---|---|---|
| **C1 windows by position from the END** (`tail`) | `tail -n 200 \| grep -c ERROR` | 0 | 0 | **UNAFFECTED.** The window is "the last N lines of whatever is there", and that is what it means before and after. The mechanism is indifferent to the file's length; only the *amount of history reachable* changes, which is the rotation working. |
| **C2 position from the START** (`tail -n +N`) | `tail -n +2554 \| wc -l` | **8,206,528** | **0** | **BREAKS, LOUDLY.** `N` is a line number in a file that no longer has those lines. This is the `bench/*/set_knob_and_restart.sh` family — **8 scripts** (`bench/14/partE2:116`, `bench/14/partE:103`, `bench/14/partE/run_arm.sh:50`, `bench/14/partD:103`, `bench/12/partE:78`, `bench/11/partF:78`, `bench/03/run_part_b.sh:120`, `bench/02/run_part_d.sh:75`) which record `LOGLINES=$(wc -l)` before a restart and then `tail -n +$((LOGLINES+1))`. All under `bench/`; **the shape is live** because it is copied for each restart, so the fix is the habit, not the files. |
| **C3 whole-file count** | `grep -c ERROR` | **309,221** | **0** | **BREAKS, SILENTLY — the false-clean.** `grep -c WARNING` 3,594 → **0**; `grep -c '^ValueError: Separator is found'` **308,032 → 0** (results 39 cites 304,957 of these; results 46 cites `grep -ac 'embed failed'` → 44). After a rotation every one of those published counts is unreproducible and the new answer is **0 for a reason that has nothing to do with the robot.** |
| **C4 bounded by a timestamp prefix** | `grep -cE '^2026-10-09 0'` | **55,420** | **0** | **BREAKS in the same way as C3** (the lines are gone), and the bound itself has a separate limit: **2,624,482 of 8,209,081 lines start with a stamp at all = 31.97 %**. The stamp is `2026-10-10 00:33:45,123` — **a space and a comma**, not a `T` and not a `Z`. |
| **C5 "the first line is the boot's"** | first stamp → last stamp | `2026-09-06 04:53:18` → `2026-10-10 00:43:03`, span **33.826 days** | `2026-10-10 00:32:42` → `00:43:03`, span **0.007 days** | **BREAKS — and this is the brief's named reader.** Any reading that takes the first stamp as the record's epoch ("304,957 incidents since 2026-09-14") gets a wrong epoch. A *rate* computed as lines ÷ span reads 242,684/day on FULL and **173,635/day on TRUNC — plausible, and therefore the dangerous one.** |
| **C6 `tail -f` / `tail -n 0 -F`** | `bench/36/partA/live-check.md:58` | — | — | **UNAFFECTED by design.** `copytruncate` never changes the inode, so even plain `-f` survives; GNU `tail` prints `file truncated` and resumes from offset 0. `-F` reopens by name, which also still resolves. |

**`tools/quiet_gate.py` — checked explicitly, and the premise was wrong.** The
orchestrating prompt asked for it as *"anything in the restart step line that
counts ERROR/WARNING in the first minute"*. **The quiet gate does not read
`brain.log` at all.** Its only file `open()` is `read_env_file_key` at `:1083`;
its sole mention of the log, at `:288`, is a docstring saying so in capitals —
*"**NOT** `brain.log`. It stamps `2026-10-02 22:54:14,328`: a SPACE and a comma,
where this column carries a `T` and a `Z`"* — and every bound it takes is on
`turns.ts` in SQLite. **It is unaffected, and not because it windows by
position: because it is not a reader.**

**The restart step line's first-minute count — also unaffected, and for a
reason worth stating.** The rule is `CLAUDE.md:1098-1101`: *"the step line
carries the count of WARNING and ERROR lines in the new child's first minute
(counts, never lines)"*. There is **no script** implementing it; it is a
hand-run `grep -c` by whoever takes the restart. It is bounded **forward from
the boot**, so rotation — which removes only lines *older* than itself — cannot
empty its denominator. The sole exposure is a restart taken inside the rotation
itself (03:30:00Z + up to 300 s of jitter), and **a restart must not be taken
in that window**. The prompt's worry — *"a rotation resets that denominator to
zero and a step line would read clean"* — is **true of a whole-file count (C3)
and not of the first-minute count**, and the two are different readings.

**One instrument fault of my own, in this very table.** My first C4 matcher was
`^2026-[0-9-]{8,10} ` and read **0** `ERROR` on a stamped line in the
*untruncated* file, from which I nearly concluded that every `ERROR` in
`brain.log` is on a traceback continuation. **The regex cannot match
`2026-10-10 `**: after `2026-` only five characters remain before the space.
Caught by the control — `WARNING`, which I know is stamped, would have read 0
too. Validated and re-run: form A (broken) **0**, form B
(`^2026-[0-9]{2}-[0-9]{2} `) **2,624,482**, form C (`^2026-[0-9-]{5} `)
**2,624,482** — B and C agree and A is 0, which is the validation. The corrected
reading: **309,021 of 309,221 `ERROR` hits (99.94 %) ARE on stamped lines**;
only 200 hide in continuations. The stamp anchor is sound to 0.06 %, and my
first claim is retracted.

### A.5 What rotating will cost a reader, and the one habit that fixes it

Every C2/C3/C4/C5 reading becomes reproducible again by reading the **set** and
not the file:

```
zgrep -c PATTERN ~/.local/state/hexapod/log/brain.log*     # .log, .log.1, .log.N.gz
```

`zgrep` reads plain and gzipped members, so one glob spans the whole retained
history. A published count taken over `brain.log` alone, after the first
rotation, is a count over *since the last rotation* and should say so.

### A.6 THE COMMANDS — RYAN'S, IN ORDER

**Step 0 (optional, recommended, and the only one that touches a live file).**
Tighten the mode so every rotated copy inherits `0600` instead of `0664`. Safe
with the units running — the open fd is unaffected by a mode change:

```
chmod 600 ~/.local/state/hexapod/log/brain.log ~/.local/state/hexapod/log/perception.log
ls -l ~/.local/state/hexapod/log/
```

**Step 1 — install (nothing rotates yet).**

```
mkdir -p ~/.config/logrotate ~/.config/systemd/user
install -m 0644 deploy/logrotate-hexapod.conf    ~/.config/logrotate/hexapod.conf
install -m 0644 deploy/hexapod-logrotate.service ~/.config/systemd/user/
install -m 0644 deploy/hexapod-logrotate.timer   ~/.config/systemd/user/
systemctl --user daemon-reload
```

**Step 2 — parse it before it can touch anything.** `-d` makes no change to
the logs or the state file:

```
/usr/sbin/logrotate -d --state ~/.local/state/hexapod/logrotate.status \
    ~/.config/logrotate/hexapod.conf
```

Expect: `reading config file`, `compress_options is now  -6`,
`Handling 1 logs`, and for each file *"log does not need rotating (log has
already been rotated)"* — that last line is **the `--force` fact of § A.3**,
not a problem.

**Step 3 — `df` and the sizes before.**

```
df -h $HOME; ls -l ~/.local/state/hexapod/log/
systemctl --user show brain.service perception.service -p MainPID -p ActiveState
```

**Step 4 — the first rotation, BY HAND, `--force`.** Expect a few seconds (0.42 s
on tmpfs for 812.5 MiB; the NVMe will be slower) and a transient +812.5 MiB:

```
/usr/sbin/logrotate --force --state ~/.local/state/hexapod/logrotate.status \
    ~/.config/logrotate/hexapod.conf
```

**Step 5 — verify, and the verification is four readings.**

```
ls -l ~/.local/state/hexapod/log/            # brain.log small, brain.log.1 ~557 MiB
df -h $HOME                                  # free unchanged (delaycompress)
# the sink survived: the unit is still writing into the SAME inode
stat -c 'inode %i  size %s' ~/.local/state/hexapod/log/brain.log
ls -l /proc/$(systemctl --user show brain.service -p MainPID --value)/fd/1
sleep 20; wc -l < ~/.local/state/hexapod/log/brain.log   # non-zero: a new line landed
# the following minute's ERROR/WARNING counts, per the brief
grep -cE '^2026-[0-9]{2}-[0-9]{2} [0-9:,]+ ERROR '   ~/.local/state/hexapod/log/brain.log
grep -cE '^2026-[0-9]{2}-[0-9]{2} [0-9:,]+ WARNING ' ~/.local/state/hexapod/log/brain.log
grep -cE '^2026-[0-9]{2}-[0-9]{2} [0-9:,]+ (ERROR|WARNING) ' ~/.local/state/hexapod/log/perception.log
```

**Step 6 — arm the timer.**

```
systemctl --user enable --now hexapod-logrotate.timer
systemctl --user list-timers hexapod-logrotate.timer
systemctl --user status hexapod-logrotate.service   # inactive(dead), never run yet
```

**Step 7 (optional) — take the 775 MiB back tonight** instead of at 03:30Z
tomorrow. `delaycompress` leaves the `.1` uncompressed on purpose; compressing
it by hand is the only thing that frees the backlog now:

```
nice -n 10 gzip -6 ~/.local/state/hexapod/log/brain.log.1 \
                   ~/.local/state/hexapod/log/perception.log.1
ls -l ~/.local/state/hexapod/log/; df -h $HOME
```

Expect ~37.4 MiB of `.gz` and ~775 MiB freed. **It makes the next rotation's
`.1 → .2` a `.gz → .gz` move, which logrotate handles**; the only cost is that
the `delaycompress` generation is no longer uncompressed.

---

### A.7 TAKEN LIVE — 2026-10-10 04:06–04:08Z, and the unit as written DID NOT RUN

**A.6's steps are no longer Ryan's to run.** They were taken in this session
under his standing word (*"I shouldn't need to be the one to do it"*). What
follows is what the box did, not what was planned.

**Step 0, taken rather than left optional.** `chmod 600` on both live files
*before* the first rotation. The reason it was not left as a choice: under
`copytruncate` every copy inherits the source's mode, so a `0664` live file
mints fourteen world-readable compressed generations of Ryan's transcripts, and
the only cheap moment to prevent that is before rotation 1. Verified on the
output, not on the input — both `.1` files came out **`600`**.

**Preconditions, read first:** `Linger=yes`; `logrotate 3.21.0`; 36,728,823,808 B
free; brain fd 1 `flags:0402001` (`O_WRONLY|O_APPEND|O_LARGEFILE`) onto the live
path, as A.1 recorded. All three installed copies' sha256 matched their repo
sources.

**The first rotation, hand-driven with `--force`:** **0.75 s** wall, 1,868 KiB max
RSS — within a rounding error of A.3's lab figure of 0.42 s on tmpfs.

| | before | after |
|---|---|---|
| `brain.log` inode | 14026949 | **14026949 — unchanged** |
| `brain.log` size | 586,907,833 | **91 B**, then 4,028 B 21 s later |
| `perception.log` inode | 14062474 | **14062474 — unchanged** |
| `perception.log` size | 267,553,191 | **0 B**, then 1,418 B |
| `brain.log.1` | — | 586,907,833 B, mode 600, **frozen** |
| `perception.log.1` | — | 267,553,191 B, mode 600, **frozen** |
| free | 36,728,762,368 | 36,728,754,176 — **unchanged, as predicted** |

Both sides of the claim were driven: the inodes did not move, so the held fds
are still valid; the live files **grew** after the truncate while the `.1` files
stayed at exactly their rotation sizes, so no write went into a rotated file.
And the head is not sparse — 4,028 B occupying 8 blocks = 4,096 B allocated —
which is A.3's `O_APPEND` prediction confirmed on the real files.

**THEN THE UNIT WAS DRIVEN, AND IT FAILED.** The rotation above was a `logrotate`
run by hand. The *unit* had never executed, and when started it refused:

```
hexapod-logrotate.service: Failed to drop capabilities: Operation not permitted
hexapod-logrotate.service: Control process exited, code=exited, status=218/CAPABILITIES
```

`ProtectKernelTunables` and `ProtectKernelModules` each imply a
`CapabilityBoundingSet` drop, and a per-user manager is unprivileged, so it
cannot manipulate the bounding set and rejects the unit **before**
`ExecStartPre`. Four directives were removed (`ProtectKernelTunables`,
`ProtectKernelModules`, `ProtectControlGroups`, `RestrictSUIDSGID`); `PrivateTmp`
and `NoNewPrivileges` survive because they were *driven to a successful start*,
not because they looked prudent. Re-driven after the fix: start returned 0,
journal `Finished`, and **no generation was consumed** — `.2` does not exist and
`brain.log.1` is byte-identical, because the state file already read `2026-10-10`
and `daily` made it the no-op it had to be.

**Had the unit not been driven, every instrument in this section would have read
green and the rotation would never have happened.** The install succeeded, the
timer was scheduled, the hand-driven rotation worked, and
`systemctl --user show -p Result` said `success` — on a unit that had never run
once. The timer would have failed at 03:33Z every night and the logs would have
resumed unbounded growth behind a receipt that said otherwise. Two instrument
notes worth carrying:

* **`Result=success` is a default, not a measurement.** It reads `success` on a
  unit with no execution history at all. The fields that actually move are
  `ExecMainStartTimestamp` / `InactiveExitTimestamp` — both empty before, both
  `04:07:44 UTC` after.
* **`ActiveEnterTimestamp` is the wrong field for a `Type=oneshot`** without
  `RemainAfterExit`: it stays empty even on a run that finished successfully. It
  was the field this session asked with first, and it would have said "never ran"
  about a run that did.

**The no-op was the right way to test it.** Driving the unit on a day the state
file already recorded cost nothing — no generation, no copy, no truncate — and
still exercised the sandbox, `ExecStartPre`, the `--state` path and the config
path. A test that cannot consume a generation is the one to run first.

**State now:** timer `enabled`, next **Sun 2026-10-11 03:33:43 UTC** (03:30 + the
configured jitter). State file records `2026-10-10-4:6:17` for both logs.
Generations: `.1` for each, uncompressed, as `delaycompress` specifies.

**The one prediction left to check, and the date it falls:** rotation 2 at
03:33:43Z on 2026-10-11 should turn each `.1` into a `.2.gz`, leaving ~16 MiB
live + ~16 MiB `.1` + 37.4 MiB of `.2.gz`, and free about **775 MiB**. If free
space has not moved by ~04:00Z on 10-11, the timed run did not fire and this
section's green is wrong.


## B. THE DECLINE THAT WRITES NO ROW

### B.1 Both sites, read

`perception/src/perception/sev.py`, on `origin/main` `6dcbd1aa`:

* **`:2661-2667`** (the decline block opens at `:2648`) — the **motion**
  decline. Increments
  `c.skipped_motion_absent`, stamps `_last_motionfire_skip_at`, sets
  `last_motionfire_skip`, **and queues `self._call_row(... result_class=
  RESULT_FILTERED_ABSENT, trigger=TRIGGER_MOTION, gate=gate ...)`.**
* **`:2673-2684`** — the **low-fire** decline. Increments
  `c.skipped_lowmotion_absent`, stamps `_last_lowfire_skip_at`, sets
  `last_lowfire_skip` (`at`, `why`, `absent_s`, `n_present`, `source`) and
  **`return`s.** No row.

The brief's and the prompt's line numbers are both correct against
`6dcbd1aa`.

### B.2 The fix

The same row, through the same writer (`_call_row` → `_queue_row`), with
`gate=gate` and every call-shaped field `None`. `last_lowfire_skip` and
`skipped_lowmotion_absent` are **kept** — they are live surfaces
(`presence()["last_skip"]`, `describe()["health"]`) and the row is beside them.

**The trigger is `TRIGGER_LOWMOTION`, and that is a decision.** The literal
reading of *"write the row the motion decline writes"* would copy
`TRIGGER_MOTION`, and it would make the row lie. Three reasons; the first is
sufficient:

1. **This branch is the `elif` to `gate.motion >= self.motion_thresh`**, so
   `gate.motion < motion_thresh` is the *condition* for being here. A row
   stamped `trigger='motion'` would assert a motion fire while carrying, in its
   own `gate_motion` field, the measurement that there was no motion fire to
   make.
2. The fire this declined **would have been** a low-motion fire: eight lines
   below, the allowed path of this same branch sets
   `trigger = TRIGGER_LOWMOTION`.
3. The two declines come from **different gates behind different knobs** —
   `motionfire_absent_grace_s` (0.0, off by default) against
   `lowfire_needs_presence` (`True`) measured on `lowmotion_interval_s` (25.0) —
   with different counters. `trigger` is the **only** field on the row that
   separates them, so collapsing both onto `motion` would make *"which gate
   declined this, and therefore which knob moves it"* unrecoverable from the
   ledger, which is the one thing the row is for.

Checked before deciding: **nothing** in the tree reads `filtered_absent` as
implying `trigger='motion'` (`grep` over `perception/`, `brain/`, `tests/`,
`docs/rules`, `docs/contracts`), and `_call_row` does not validate `trigger`
against a set.

### B.3 The test, red on the pre-fix code

Four tests appended to `tests/rules/test_perception_motion_presence_gate.py` —
**that file and not `test_perception_sev.py`**, because *"a decline carries a
`filtered_absent` row"* is one rule about two branches and the two rows must
agree on every field but `trigger`; held apart in two files they drift, and the
drift is silent.

| test | what it takes |
|---|---|
| `test_the_lowfire_decline_writes_the_row_the_motion_decline_writes` | the counter **and** the sticky field still there; exactly one row; `set(row) == SEV_CALL_WRITES` **on equality**; `result_class == 'filtered_absent'`; `trigger == TRIGGER_LOWMOTION` **and** `== "lowmotion"` **and** `!= TRIGGER_MOTION`; `gate_motion == 0.0 < MOTION_THRESH`; the engine never reached; thirteen call-shaped fields all `None` |
| `test_the_two_declines_are_told_apart_by_trigger_and_only_by_trigger` | both arms in one test: low-fire rows all `lowmotion`, motion rows all `motion`, same `result_class`, same key set, and each counter moved on its own side only |
| `test_the_lowfire_row_is_seen_to_fail_against_a_rowless_decline` | **SEEN TO FAIL.** With `_queue_row` suppressed the decline is exactly what the branch did for its whole life, and `_declines(stage) == []` while the counter moves — so the row assertion above *can* fail |
| `test_the_lowfire_row_is_one_per_declined_fire_and_not_one_per_tick` | 102 ticks at 1 Hz over four whole 25 s intervals → **3–5** rows, never ~100; rows and counter equal; the stamps' gaps all ≥ the interval |

**A harness fault found and recorded, because it read a false zero.** The first
version of the driver ticked twice (fire, then jump past the interval) and read
`fires_lowmotion=1, skipped_lowmotion_absent=0` — **no decline at all**.
`SevStage.__call__` returns inside `if self._armed is not None`, so the tick
after a fire assembles the clip and **decides nothing**. A third tick past
`POSTROLL_S` is required to disarm, and the helper now asserts
`stage._armed is None` before the tick it is testing.

**REVERSE-APPLY RED.** `git checkout -- perception/src/perception/sev.py`
(marker count 1 → 0), tests unchanged, **3 of the 4 go red**:

```
E   AssertionError: 0 filtered_absent rows for one decline
E   assert 0 == 1
E    +  where 0 = len([])

E   AssertionError: one of the two arms declined nothing
E   assert ([])

E   AssertionError: 0 rows against 4 counted declines: the row and the counter must move together
E   assert 0 == 4
E    +  where 0 = len([])
E    +  and   4 = SevCounters(ticks=102, ... fires_lowmotion=1, ...).skipped_lowmotion_absent
```

The fourth is the **seen-to-fail control** and passes on both trees by design:
its job is to prove the main assertion can fail, which that `0 == 4` is.
Restored, all 28 in the file green.

### B.4 The before-census

**The window is bounded ISO-`T` with a `Z`, and the shape of the column was
asserted first**: every one of the 84,742 `perception.sev` rows has
`length(ts) = 24`, `substr(ts,11,1) = 'T'`, last char `'Z'`.

**And the SQLite bound trap was run in both forms on one question**, because
`datetime('now','-24 hours')` returns a *space*-separated stamp and `0x20 <
0x54`, so a space-form bound admits everything since midnight:

| bound form | value | `perception.sev` rows admitted |
|---|---|---|
| `datetime('now','-24 hours')` | `2026-10-09 01:00:48` | **5,274** |
| `strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')` | `2026-10-09T01:00:48Z` | **4,829** |

**445 rows of inflation, 9.2 %, on the same question.** Every figure below uses
the `T` form.

**The census**, window `2026-10-03T01:01:07Z → 2026-10-10T01:01:07Z` (7 days).
**Denominator printed first: 27,472 `sev_call` rows.**

| `result_class` | `trigger` | n | first | last |
|---|---|---|---|---|
| `non_event` | motion | 17,117 | 2026-10-03T01:21:25.664Z | 2026-10-09T23:12:23.299Z |
| `event` | motion | 5,415 | 2026-10-03T01:21:17.205Z | 2026-10-09T23:01:52.470Z |
| **`filtered_absent`** | **motion** | **2,164** | 2026-10-03T01:21:02.037Z | 2026-10-09T23:33:47.128Z |
| `camera_narration` | motion | 1,471 | | |
| `non_event` | **lowmotion** | 1,131 | 2026-10-03T04:00:53.333Z | 2026-10-10T00:28:49.323Z |
| `event` | **lowmotion** | 118 | | |
| `camera_narration` | **lowmotion** | 42 | | |
| `static_onset` | motion | 13 | | |
| `static_onset` | **lowmotion** | 1 | | |
| **`filtered_absent`** | **lowmotion** | **0** | — | — |

**`filtered_absent` × `lowmotion` is 0 in the window and 0 for all time** —
all-time `filtered_absent` is **4,097**, every one of them `motion`. The zero
is read against a detector that has fired 4,097 times, so it is a real absence
and not a blind instrument; and the low-fire trigger demonstrably **does** write
rows in every *other* class (1,131 + 118 + 42 + 1 = 1,292 of them in the
window), so it is **the decline alone** that is invisible.

**And the number the census cannot show, from the live counters.** The
perception process running now (pid 2691971, started 00:28:41Z) reports on its
`tick_summary` rows:

| `ts` | `skipped_lowmotion_absent` | `skipped_motion_absent` | `fires_lowmotion` |
|---|---|---|---|
| 2026-10-10T00:57:45.703Z | 69 | 0 | 1 |
| 2026-10-10T00:58:45.774Z | 71 | 0 | 1 |
| 2026-10-10T00:59:45.875Z | 74 | 0 | 1 |
| **2026-10-10T01:00:45.931Z** | **76** | **0** | 1 |

**76 low-fire declines in 32 minutes and 0 rows for any of them**, while
`skipped_motion_absent` is 0 in the same process — so at this moment **every
presence decline on this box is invisible.**

**THE "AFTER" QUERY — RYAN'S, after the gated perception restart.** Substitute
the restart's own UTC instant for `<RESTART_ISO>` (the form is
`2026-10-10T0H:MM:SSZ`, `T` and `Z`, 24 characters):

```sql
-- the denominator FIRST, so a zero below is read against it
SELECT count(*) AS sev_call_rows_since_restart
  FROM ledger
 WHERE writer = 'perception.sev'
   AND ts >= '<RESTART_ISO>'
   AND json_extract(json, '$.event') = 'sev_call';

-- the census: result_class x trigger, counts only
SELECT json_extract(json, '$.result_class') AS result_class,
       json_extract(json, '$.trigger')      AS trigger,
       count(*)                             AS n,
       min(ts) AS first_ts, max(ts) AS last_ts
  FROM ledger
 WHERE writer = 'perception.sev'
   AND ts >= '<RESTART_ISO>'
   AND json_extract(json, '$.event') = 'sev_call'
 GROUP BY 1, 2
 ORDER BY 3 DESC;

-- the one row the fix adds, and it must now be non-zero
SELECT count(*) AS lowmotion_declines_with_a_row
  FROM ledger
 WHERE writer = 'perception.sev'
   AND ts >= '<RESTART_ISO>'
   AND json_extract(json, '$.event') = 'sev_call'
   AND json_extract(json, '$.result_class') = 'filtered_absent'
   AND json_extract(json, '$.trigger') = 'lowmotion';

-- THE RECONCILIATION, which is the real check: the row count must equal the
-- counter delta. `skipped_lowmotion_absent` is per PROCESS and resets to 0 at
-- the restart, so after a gated restart the newest tick_summary's value IS the
-- delta -- and it must equal the count above.
SELECT ts,
       json_extract(json, '$.stage_counters.sev.skipped_lowmotion_absent')
         AS counter_says
  FROM ledger
 WHERE writer = 'perception.tick'
   AND json_extract(json, '$.event') = 'tick_summary'
   AND ts >= '<RESTART_ISO>'
 ORDER BY id DESC LIMIT 1;
```

Run it against `file:$HOME/.local/share/hexapod/hexapod.db?mode=ro`. The
database is in **`share`, not `state`**.

**The cost, measured, because the brief did not ask for it and Ryan should
have it.** In a permanently empty room the low-fire declines once per
`lowmotion_interval_s` = 25 s, so this adds **at most 3,456 rows/day**. The row
size is **measured off the 4,097 existing `filtered_absent` rows, not taken
from the docstring**: `length(json)` is **529–533 B, mean 532.5 B** (the
`_call_row` docstring's `~439 B` is its design estimate for the class and is
19 % low). So **1.76 MiB/day** at the ceiling, against a ledger already writing
18–25 MB/day — **+7 to 10 %**. Observed rate during tonight's empty stretch:
142/hour. That is **more rows than the motion side has ever written** (4,097
all time), and it is the price of the question *"why did `sev_call` stop for 36
minutes"* being answerable at all. `docs/contracts/store.md` rule 2 never
prunes `ledger`.


### B.5 THE AFTER-CENSUS, AND B.4's PREDICTION SCORED (2026-10-14, gx10-1)

B.4 is titled "The before-census" and the brief asked for the census "before and
after the perception restart". This is the after half. Taken 2026-10-14
11:4xZ against `file:$HOME/.local/share/hexapod/hexapod.db?mode=ro`.

**THE PUBLISHING RESTART IS NOT THE CURRENT PROCESS, AND THE BOUNDS ARE
BOTH-SIDED.** The writer landed at `2ce591d2`, 2026-10-10T03:01:49Z, and the
first `lowmotion` row in the store's life is **2026-10-13T00:13:15.069Z** --
1 h 32 m into the process that started 2026-10-12T22:41:13.184Z, which is
therefore the publishing restart, three days after the commit. Perception's own
`tick_started` rows give three processes since the commit and the counts are
bounded on both sides by them, per the per-boot rule; a one-sided "since the
restart" bound pooled two processes on the first attempt and read 940/88.

| perception process (`tick_started` bounds) | `lowmotion` | `motion` | lowmotion share | all `sev_call` |
|---|---|---|---|---|
| 2026-10-12T22:41:13 -> 2026-10-13T07:55:13 | 294 | 88 | 77.0 % | 1,695 |
| 2026-10-13T07:55:13 -> 2026-10-13T12:25:46 | **646** | **0** | **100 %** | 649 |
| 2026-10-13T12:25:46 -> now | 1,681 | 702 | 70.5 % | 4,911 |

**The before-control.** Over the seven days ending at the commit
(2026-10-03T03:01:49Z -> 2026-10-10T03:01:49Z): `motion` 2,293 and `lowmotion`
**ABSENT** -- no rows, so no key, which is not a zero. (B.4's 2,164 is the same
cell over a window anchored two hours earlier; the two are different windows,
not a discrepancy.)

**THE MIDDLE PROCESS IS THE BRIEF'S PREMISE MADE VISIBLE.** For 4 h 30 m the
low-fire decline fired **646** times and the motion decline **zero**, so
`result_class='filtered_absent'` would have held not one row for that whole
stretch while SEV decided 646 times not to fire. That is the shape of
*"`sev_call` can stop for 36 minutes with no row saying why"*, four and a half
hours long, and the fix is the only reason it is readable.

**B.4's four predictions, scored.** B.4 priced this change before it shipped,
which makes it checkable:

| B.4 predicted | measured now | verdict |
|---|---|---|
| ceiling 3,456 rows/day (144/h, one per `lowmotion_interval_s` 25 s in a permanently empty room) | **73.8/h, 1,772/day** over 35.53 h | **51 % of the ceiling** -- right, and the gap is the room not being permanently empty |
| 142/hour observed in an empty stretch | 73.8/h averaged over 35.5 h of a lived-in room | consistent: the empty-stretch rate is the ceiling case |
| row size 529-533 B, mean 532.5 B (measured on the motion rows) | **532-535 B, mean 534.8 B** on the new rows | **+0.4 %**; the estimate transferred |
| 1.76 MiB/day at the ceiling | **0.90 MiB/day** | half, by the same factor as the rate |

**THE ONE PREDICTION THAT IS NOT YET TRUE, STATED AS SUCH.** B.4 wrote that this
is *"more rows than the motion side has ever written (4,097 all time)"*. That is
a claim about the STOCK and it is **false today**: `lowmotion` is 2,623 against
`motion`'s 5,304 all-time, because the motion cell has been writing since long
before this cell existed. What is true is the FLOW: `lowmotion` is 70.5-100 % of
every decline recorded since publication. At 73.8/h the stock claim becomes true
in about **72 hours**, and it should be re-read then rather than quoted now.

**What this does NOT establish.** The rows prove the branch writes and what it
writes; they say nothing about whether declining was the right decision at any
of those 2,623 instants, which is `lowfire_needs_presence`'s question and not
this one.
---

## C. THE FOUR UNREACHABLE SKIPS (ruled in mid-task)

### C.1 The census, verified against the files — and the ruling's split was half wrong

| site | what it probes | the ruling said | **measured** |
|---|---|---|---|
| `tests/rules/test_context.py:555` | `TIER_A_BASE + "/health"` = `:8000` | move | **MOVE.** Confirmed |
| `:640` | same | move | **MOVE.** Confirmed |
| `:717` | same | move | **MOVE.** Confirmed |
| `:1853` | same | move | **MOVE.** Confirmed |
| `:2112` | `LIVE_TIER_A_BASE + "/v1/models"`, env `BRAIN_TIER_A_URL`, default `:18300` | already right | **ALREADY RIGHT.** Confirmed, untouched |
| `tests/rules/test_model_gateway.py:1474` | — | already right | **THE FILE DOES NOT EXIST.** |
| `tests/contract/test_model_gateway.py:1474` | `LIVE_TIERS` at `:1447-1450`: **`:8000/health` AND `:8004/health`** | — | **NOT already right — see C.5** |

So **four move and one does not**, not "four move, two do not". The four are
one constant, `test_context.py:78`, plus two dialling helpers (`:613`
`/tokenize`, `:1836` `/v1/chat/completions`) that used it.

**`http://stub:8000` at `:1960`, `:1992`, `:2054` — LEFT ALONE**, as ruled:
fixture strings handed to `tier_a_counter` and never dialled.

**The live reading, confirmed:** `docker inspect qwen38-flash` (**not** `docker
exec`) gives **43 argv tokens** and `--port 18300`; `:8000/v1/models` → **000**,
`:18300/v1/models` → **200**, `:8000/health` → **000**, `:18300/health` → **200**.

**And the skips, verbatim, before the fix:**

```
SKIPPED [1] tests/rules/test_context.py:555:  Tier A is not answering at http://127.0.0.1:8000/health
SKIPPED [1] tests/rules/test_context.py:640:  Tier A is not answering at http://127.0.0.1:8000/health
SKIPPED [1] tests/rules/test_context.py:717:  Tier A is not answering at http://127.0.0.1:8000/health
SKIPPED [1] tests/rules/test_context.py:1853: Tier A is not answering at http://127.0.0.1:8000/health
```

### C.2 The mechanism: quiet_gate's, called and not copied

`tests/conftest.py` gains `load_quiet_gate()` (loads `tools/quiet_gate.py` by
path — it is a tool, not a package module) and
`tier_a_base_from_the_engine()`, which calls **`read_engine_argv`** and
**`tier_a_url_from_argv`** — clause 3's own two functions. **18300 appears
nowhere in the fix**: a second hard-coded port is the same fault with a
different number. The reason string carries the **argv token count** beside the
port, exactly as clause 3 prints it, so a blind read announces itself. An
unreadable argv is a **skip with a reason**, never a fallback.

The `tier_a_base` fixture then distinguishes **three** outcomes where the old
`_tier_a_up()` returned one bool for all of them plus a fourth case (wrong
port) it could not see: the argv could not be read; the engine's own port did
not answer; it answered non-200.

`_tier_a_up()` is **deleted**. `TIER_A_BASE` is **deleted**.

### C.3 The second dead constant, found by fixing the first

With the port right, the tests ran and hit **`404`**: `POST /tokenize` with
`{"model": "tier-a"}`. `TIER_A_MODEL = "tier-a"` is task 08's served-model name
from the same era as `:8000`; this engine serves **`qwen3.8-flash-next`**
(`/v1/models` lists exactly one id). Measured: `tier-a` → **404** `{"error":…}`,
`qwen3.8-flash-next` → **200** with `count`, `tokens`, `max_model_len`.

**While the probe went to `:8000` the model name was never sent, so the second
wrong constant was hidden behind the first.** And it mattered:
`Makefile:52` is `pytest -m "not replay"`, which **collects `live` tests**, so
leaving it would have turned four silent skips into **four gate failures**.
`TIER_A_MODEL` is deleted and a `tier_a_model` fixture reads `/v1/models` on
the engine's own port (one id is the answer; more than one is a skip, never a
guess at the first).

### C.4 The result: four skips become two passes and two true reasons

```
tests/rules/test_context.py -m live   ->   .s.s.      3 passed, 2 skipped
```

| test | before | after |
|---|---|---|
| `test_live_prefix_alignment_against_tier_a_tokenize` | skip, `:8000` | **PASSES** — first run since task 28 |
| `test_live_aligning_with_the_tools_text_seals_the_prompt_the_turn_sends` | skip, `:8000` | **PASSES** — first run since task 28 |
| `test_live_the_tools_field_is_templated_before_the_stable_prefix` | skip, `:8000` | **conditional skip on the engine's own 400** |
| `test_live_a_prelude_change_uncaches_one_block_on_tier_a` | skip, `:8000` | **named opt-in behind `--live`** |
| `test_live_the_counter_reports_what_tokenize_reports_minus_the_wrapper_only` | passed | passes, untouched |

**Two owner's decisions, with their reasons, because neither is a port fix.**

**(i) The tools-field test's second half cannot be measured on this engine.**
`POST /tokenize` over a **system-only** message list answers **400 `No user
query found in messages.`** — measured with and without
`add_special_tokens`, `add_generation_prompt` and `chat_template_kwargs`, so it
is the message list and not a parameter. The quantity that half measures,
`without % BLOCK_TOKENS == 0`, is an **absolute** block-boundary assertion and
not a difference, so adding a user turn to make the request acceptable would
**change the quantity rather than preserve it**. That is a decision about a
measurement, not about a port, so it is a skip carrying the engine's own words
— and the tools-ordering half **above** it did run and did pass. It flips back
to a run the day the template accepts the shape.

**(ii) The prelude test is opt-in because it inflicts the cost it measures.**
It sends **four `/v1/chat/completions`** and its method is to change the prelude
and **evict a prefix-cache block** on the engine the robot is talking through.
While `:8000` was the target that never happened. With the port read from the
argv it would run in **every `make test`**, so every lint-and-test sweep by
anyone would cost Ryan one cold turn. **Nobody chose that**, so it now needs
`--live` said out loud, and the skip reason says the engine *is* answering and
what the test would cost — which is a different statement from the false *"Tier
A is not answering at :8000"*.

### C.5 `tests/contract/test_model_gateway.py:1474` — NOT FIXED, and why

`LIVE_TIERS` (`:1447-1450`) is `{"a": ("http://127.0.0.1:8000", "tier-a"),
"b": ("http://127.0.0.1:8004", "tier-b")}` and `_tiers_are_up()` requires
**both** `/health` 200. So:

* tier **A**'s port *and* model are the same two dead task-08 constants;
* tier **B** is **not on this box at all** — `tests/contract/test_console_api.py:2061`
  has it at `http://10.0.0.46:8004/v1`, on **gx10-2** — so `127.0.0.1:8004`
  can never answer and its argv cannot be read from here;
* therefore **fixing tier A alone changes nothing observable**: the test still
  skips, for the other tier, and I would have reported a fix that moved no
  skip.

It needs gx10-2's tier-B address and a per-tier readiness decision, which is
its own item and not this one. **Recorded, not fixed.** The ruling's claim that
this site is "already right" is withdrawn by measurement.

### C.6 The test of the fix, and what it pins

`tests/rules/test_tier_a_port_resolution.py`, **9 test functions / 11
collected** (one parametrized over three host forms), **nothing dialled and
no live `docker` call** — the reader is substituted in every arm:

> **COUNT AND TABLE CORRECTED 2026-10-16, AND THE FIGURES WERE STALE BEFORE
> THAT DAY.** This section was written at **7 / 9** and the file now collects
> **9 / 11**: the two arms below marked *(added after this section was
> written)* postdate it, and the table had no row for either. Re-measured on
> `origin/main` at `f319b95a`: `grep -c '^def test_'` is **9** and
> `pytest --collect-only` reports **11 collected** — the same two figures
> before and after that commit, so 203's ARM 3b re-anchor did not move them
> and did not cause this correction. Recorded as a correction rather than
> silently updated, because a corrected figure with no note is
> indistinguishable from one that was always right, and the fact worth keeping
> is that **a count in prose grew stale for twelve days while every arm it
> describes was green.** It was found by a sub-agent reading the file for
> another task, not by any gate: nothing in the suite asserts this number.
> Results 203's ARM 3b is the general form of the same fault, caught there and
> not here.


| arm | what it pins |
|---|---|
| the port comes out of an argv | an argv on **19999** — neither `8000` nor `18300`, so **no remembered value passes** — must yield `http://127.0.0.1:19999`, and the reason must carry `13 argv tokens` and `--port 19999` |
| a second argv moves the answer | the control for the above: one fixed argv could be satisfied by a constant that happened to equal it; two cannot |
| the host too | `0.0.0.0` → `127.0.0.1`, `::` → `[::1]`, `127.0.0.2` → itself, all on 19999 |
| **the engine-down arm** | `read_engine_argv` → `(None, "docker inspect …: exit 1: No such object")` must give `None`, a reason naming the argv read, and **neither `18300` nor `8000` anywhere in it** |
| an argv with no `--port` | a **third** state, distinct from "the engine is down": the argv *was* read, the token count is in the reason, and no port is supplied |
| the regression pin | **a VALUE scan over `test_context.py`'s module namespace**, not a text scan — a text scan reddens on its own docstring. The forbidden literal is built from parts, `http://stub:8000` is explicitly allowed (it is a fixture, not a dialled address), and the scan is **seen to fail** against a global the test plants itself |
| the fixture's own skip | the fixture *function* is driven directly (requesting the fixture would skip this test too, and a test that skips is not a receipt); the pytest-9 `FixtureFunctionDefinition` accessor is **read, not remembered**, and asserted so an upgrade fails here with a clear message rather than leaving the arm unexercised |
| **the citation pin** *(added after this section was written; ARM 3b)* | ARM 3's own citation of the three allowed stub sites is **machine-checked, not prose** — the one part of ARM 3 that a reader had to trust. Anchored to three LINE NUMBERS when written, which reddened on any edit above the sites and was corrected by hand twice (147 B.2 moved them +8; 204's rewrap of a docstring one file away moved them again on 2026-10-16). **Re-anchored to the AST on 2026-10-16** (results 203): the citation is the three enclosing test FUNCTION NAMES, the reading is an `ast` walk for a call spelled `tier_a_counter` whose first positional argument is the stub literal, and the hand-written side is a tuple compared as a sorted multiset plus a literal `3` that is deliberately **not** `len()` of that tuple — so a fourth site reds on the count and on the names, and a reflow reds on nothing |
| **every `live` test takes the fixture** *(added after this section was written; ARM 4)* | a COUNT, where ARM 3 is absence-shaped: all **5** `live` tests in `test_context.py` take `tier_a_base`, **with the denominator `len(live) == 5` asserted on purpose** so the resolved count cannot be satisfied by deleting a `live` test instead of converting it. The history is checkable — 0 before task 153 C, 4 after it, 5 now — and a new `live` test reds this arm by design |

**The engine-down arm is EXERCISED, not waived.** The ruling allowed *"say
plainly that the engine-down arm is unexercised"* if both arms could not be
driven without stopping the engine. Substituting `read_engine_argv` drives it
without touching the engine, so the waiver is not used. Stopping the engine
would cost a **9 min 21 s** Tier A outage (measured, `130-phase-a-arming.md`)
and this session may not take it.

**REVERSE-APPLY RED, both arms:**

```
# (a) test_context.py reverted, conftest kept -- the regression pin fires and NAMES the offender
E   AssertionError: a Tier A URL on the old port is back in a module global of test_context.py:
    ["TIER_A_BASE = 'http://127.0.0.1:8000'"]. The port comes from the engine's argv through the
    `tier_a_base` fixture; a literal is the fault.
E   assert ["TIER_A_BASE....0.0.1:8000'"] == []

# (b) conftest reverted too -- 6 of 9 red
E   AttributeError: module 'hexapod_tests_conftest_under_test' has no attribute 'load_quiet_gate'
```

---

## D. WHAT WAS WRONG IN THE BRIEF, THE PROMPT, AND OUR OWN RESULTS FILES

**In the brief (`docs/tasks/153-logs-and-silent-declines.md`)**

1. **A.1 asks for the `StandardOutput` lines "as `systemctl --user show`
   reports them", and `show` cannot report them.** It normalises
   `append:<path>` to the bare verb `append`; the path appears in no property
   of either unit's 287-line output. `systemctl --user cat` is the instrument.
   (§ A.1)
2. **The figures are two days stale, not hours.** `533 MB` against a measured
   557.5 MiB at ~14 MiB/day; `251 MB` against 255.0 MiB; `37 GB free` against
   **35 G**. (§ A.1)
3. **`perception.service:243-244` is the INSTALLED file's numbering.** The
   repo's `deploy/perception.service` has it at `:256-257` — the two have
   drifted. Both citations are right about different files. (§ A.1)
4. **A.3's "both units' ERROR counts in the following minute 0" is an
   expectation, not a check.** `brain.log` holds 309,021 stamped `ERROR` lines
   over its life, 308,032 of them one recurring `ValueError` family (results
   39's 304,957, re-measured). Whether the following minute is 0 depends on
   the robot, not on the rotation; the command is in § A.6 and the number is
   whatever it is.
5. **A.4's "every tool and test that opens `brain.log` by path" — in the live
   tree there are none.** The reader population is `bench/` artefacts and
   hand-run command lines in `docs/`. (§ A.4)

**In the orchestrating prompt**

6. **`tools/quiet_gate.py` is not a reader of `brain.log`.** It was named as
   the thing to check; it has no `open()` of it, no `ERROR`/`WARNING` count
   over it, and a docstring at `:288` saying so in capitals. Unaffected
   because it is not a reader, not because it windows by position. (§ A.4)
7. **The first-minute ERROR/WARNING count in the restart step line is not
   broken by rotation.** It is bounded *forward from the boot*; rotation
   removes only lines older than itself. The false-clean the prompt describes
   is real and belongs to the **whole-file** count (C3). (§ A.4)
8. **`CLAUDE.md:3241-3250` is not the re-run rule.** The re-run rule is
   **`CLAUDE.md:3268-3280`**. `:3241-3250` is the passage about the anchored
   `^FAILED ` count being right for a test-orders log and wrong for a
   test-clock log — a different rule. Cited twice in the prompt.
9. **The four `--live` sites' split was "four move, two do not"; it is four
   move and ONE does not.** `tests/rules/test_model_gateway.py` does not
   exist, and `tests/contract/test_model_gateway.py:1474` is not already
   right. (§ C.1, § C.5)
10. **`~2.37M of 7.95M lines start with a stamp` → re-measured
    2,624,482 of 8,209,081 = 31.97 %.** Same shape, moved.
11. **`brain.log` grew ~24 MB "in the hours since" is not consistent with any
    measured rate on this box**: 24 MiB is 1.8 days at 14 MiB/day, and the
    file grew 58,510 B in ten minutes (8.4 MiB/day) during this session.

**In our own results files — the harder class, because they sound settled**

12. **`docs/results/130-phase-a-arming.md`:1840 cites `CLAUDE.md:3241-3250`
    for the re-run rule.** Wrong line range, same error as (8). The sentence
    it quotes ("Every such event is appended to …'s flake tally with its
    receipt, so the rate is measured") is real and begins at **`CLAUDE.md:3280`**.
13. **`docs/results/130-phase-a-arming.md`:1851 attributes to `CLAUDE.md` a
    sentence CLAUDE.md does not contain**: *"A SIGSEGV is never re-run: the
    rule's second condition exists for it."* `grep -rn 'SIGSEGV is never
    re-run' CLAUDE.md docs/` returns **one** hit — results 130's own quotation
    of it. It is a *correct paraphrase* of conditions 1 and 2, and the same
    cell states those two conditions correctly in its own words, so the
    reasoning is sound and only the attribution is invented. **A fabricated
    verbatim quote in a results file is still a fabricated citation**, and it
    has already propagated into a task prompt.
14. **`docs/results/130-phase-a-arming.md`:1813 is CORRECT** and is recorded
    here because I suspected it and checked: it cites `sev.py:2673-2684` as
    the shape of the `filtered_absent` family, which is exactly the low-fire
    decline that writes no row — the site item B fixes. `133-phantom-
    confirmation.md`:417 cites `:2661-2667`, the motion site, also correctly.

**My own faults this session, with their controls**

15. **A C4 matcher that read a false zero.** `^2026-[0-9-]{8,10} ` cannot
    match `2026-10-10 ` and read **0** stamped `ERROR` lines in a file holding
    309,021 of them, from which I nearly published "every `ERROR` in
    `brain.log` is on a traceback continuation". Caught by the control
    (`WARNING`, known to be stamped, would also have read 0), validated three
    ways, retracted, re-measured: **99.94 %** of `ERROR` hits are on stamped
    lines. (§ A.4)
16. **A census query against a column that does not exist.** `SELECT event …
    FROM ledger` → `no such column: event`. The event lives inside `json`
    (`json_extract(json,'$.event')`). Caught by reading the schema first,
    which is the rule.
17. **A test harness that read `skipped_lowmotion_absent = 0` and would have
    "proved" the fix unnecessary.** Two ticks cannot drive this branch:
    `__call__` returns inside `if self._armed is not None`. Now asserted
    (`stage._armed is None`) before the tick under test. (§ B.3)
18. **A `zip(..., strict=True)` over `stamps` and `stamps[1:]`**, which cannot
    have equal lengths — `ValueError` on the first run. Replaced with an index
    range.
19. **A prose line in this file said the motion decline is `sev.py:2648-2667`**
    when `:2648` is where the decline block opens and `:2661-2667` is the
    `_queue_row(_call_row(...))` call the brief names. Corrected here; **the
    commit message still carries `:2648-2667`** and is not amended, because
    the four-gates receipt had already recorded that HEAD.
20. **`Makefile:129-130`**, which results 130 cites for the trailing replay
    invocation, is an echo at `:129` and the command at `:130`. Kept as the
    pair, as 130 has it, and noted.

---

## E. THE FOUR GATES

**Receipt** `/dev/shm/hx153/gates/receipt.txt`, **HEAD `d7aeec19`**,
**TREE `22f59faa`**, `dirty-lines-before 0`.

**Read by COUNT, and the byte size against a floor FIRST**, because a missing
or truncated receipt otherwise reads as a pass: **`receipt.txt` is 2,250 B**
against a floor of 1,500, and by count it carries **four** `GATE ` lines and
one `sum-of-exits`. **`sum-of-exits 4` — THE RECEIPT IS RED**, from
`test-orders` (2) and `test-clock` (2).

**`tools/four_gates.sh` exits 0 on a red receipt** — its last statement is the
`RECEIPT end` echo inside the braced group, and `grep -n 'exit \$rcs'` over the
file returns nothing. **`sum-of-exits` is the only verdict** and nothing chains
on the script's status. (Confirmed by reading the file this session; gx10-2's
first item when it resumes.)

### The clock-log mtime column, which is the discriminating one

`four_gates.sh` copies `/tmp/test-clock.$d.log` with **`cp -f` and no `-p`** and
**no mtime check**, from a path shared with every other receipt on this box, so
the three copies all carry the instant of the copy and cannot distinguish a
fresh log from a stale one. **The SOURCE mtimes are the column that can**, and
they were recorded before the run started:

| offset | SOURCE mtime BEFORE the gates | size |
|---|---|---|
| +30 | 2026-10-10 00:01:47.140289847 +0000 | 14,525 |
| +180 | 2026-10-10 00:08:38.478237130 +0000 | 14,532 |
| +400 | 2026-10-10 00:15:29.529083626 +0000 | 14,530 |

(AFTER-values and the copies' single stamp are in § E.2.)

### E.1 THE REPLAY ARM PASSED AND THEN FAILED INSIDE ONE RECEIPT

**This is the strongest form of this finding yet taken, and it was not
planned.** The arm runs **twice** per receipt — once at the end of `make test`
(`Makefile:53-54`) and once as `test-orders`' trailing invocation
(`Makefile:129-130`). In this receipt the two runs disagreed, twenty minutes
apart, **on one tree, with the engine resident at a constant 89,217 MiB**:

| arm | window | NVRM / kernel-lines in that window | the two cases | gate |
|---|---|---|---|---|
| `make test`'s | 01:06:55Z → **01:14:11Z** | **0 / 0** | **both PASS**, 20.49 s | `GATE test exit 0` |
| `test-orders`' trailing | 01:14:11Z → **01:34:54Z** | **32 / 32** | **both exit 139**, SIGSEGV | `GATE test-orders exit 2` |

`VLLM::Worker` read **89,217 MiB** before the first arm, between them and after
the second — it did not move. **So engine residency cannot be the
discriminator**: it was identical across a pass and a fatal failure of the same
two cases. And 89,217 MiB is **6,534 MiB MORE** than the 82,683 MiB of the
2026-10-09 23:54:49Z fatal arm, and 790 MiB more than the 88,427 MiB results
130 records after the engine restart.

**What DID differ between the two arms** is the only thing that differed: the
failing one ran **after three more complete suites** — `test-orders`' three
shuffled orders, each `8084 passed, 20 skipped` in 412.02 / 410.26 / 409.53 s,
so **24,252 further tests and 20.7 minutes of work** between the pass and the
failure. That is a within-receipt, constant-engine contrast, which is a
stronger instrument than the between-receipt one, and it points at accumulated
process/driver state rather than at the engine's resident bytes.

**RESULTS 130's CONTROLLED CONTRAST IS REFINED, NOT CONTRADICTED.** Its two
rows (engine up at 82,683 MiB → 139 and 32 NVRM; engine stopped → pass and 0
NVRM) remain exactly as measured, and the engine-stopped procedure still works.
What is refuted is the **deterministic** reading — *"the engine being resident
is the condition"* — because tonight the arm passed with the engine resident
and more loaded. **RYAN-DECISIONS 51's direction is unaffected**: when it fails
it still costs a nine-minute Tier A outage to get a green arm, and that is
still the number to beat.

#### The red, in full

**Both failing case ids**

```
FAILED tests/replay/test_perception_gate.py::test_the_recorded_sequence_replays_clean[34-c3-enter-dwell-leave-682]
FAILED tests/replay/test_perception_gate.py::test_the_recorded_sequence_replays_clean[34-c3-one-person-370]
```

**The failing assertion, verbatim** (`tests/replay/test_perception_gate.py:219`)

```
>       assert run.returncode == 0, (
E       AssertionError: `uv run --no-sync --with nvidia-nvimgcodec-cu13==0.9.0.20 --with
        opencv-python-headless==5.0.0.93 --with tensorrt==11.3.0.99 --with cuda-python==13.4.1
        perception-tick --replay /home/ryan/bench-archive/31/34-c3-enter-dwell-leave --assert-rules
        --report .../34-c3-enter-dwell-leave.json --derived-dir .../34-c3-enter-dwell-leave-derived`
        exited 139
E         stderr is not the known-healthy string: 826 -> 896 bytes, sha16 763a40a4588f6103 -> a64bf38f43313419
E         +[ERROR] [nvimgcodec] Failed to retain CUDA primary context
E       assert 139 == 0
```

**Identical for both children**, and **byte-for-byte identical to the
2026-10-09 23:54:49Z fatal row**: `826 → 896 B`, sha16 `763a40a4588f6103 →
a64bf38f43313419`, **one** added line. The 826-byte healthy baseline is present
whole inside the 896, so the child finished loader init and died at context
acquisition — the fatal signature, distinct from the 22:52Z non-fatal nvjpeg
allocator line (1,175 B / `ae29ee27`).

**NVRM, BOUNDED TO THE GATE'S OWN WINDOW, WITH ITS KERNEL-LINE DENOMINATOR**

| reading | value |
|---|---|
| `since-mechanism-check` (the bound driven over a span that must have lines) | **1,586 kernel lines** since boot `@1791424563` = 2026-10-08T01:56:03Z — **non-zero, so every NVRM row below is a reading** |
| `nvrm-prior-hour` | `nvrm=8 kernel-lines=11` since `@1791590815` — and those 8 are **not new**: results 130 attributes exactly them to the engine's own load across the 00:25Z restart (`41 → 49`) |
| boot total at the receipt's start | **49** |
| boot total after the PASSING arm (measured 01:19Z) | **49** — unchanged |
| boot total after the FAILING arm | **81** |
| **81 − 49** | **32, every one inside the failing arm's window** |
| the failing window, 01:14:11Z → 01:34:54Z | **nvrm=32, kernel-lines=32** |
| the passing window, 01:06:55Z → 01:14:11Z | **nvrm=0, kernel-lines=0** |
| the lines themselves | **32 × `NV_ERR_NO_MEMORY`**, from `kgrctxAllocCtxBuffers` (8) and `kgrctxAllocMainCtxBuffer` (8) |
| burst minutes | **one**: `2026-10-10T01:34` |

**THE PASSING WINDOW'S `0` IS NOT A READING ON ITS OWN** — `kernel-lines=0`
means the window had nothing in it at all, which is precisely the ambiguity
`four_gates.sh`'s zero-check exists to flag. **The boot-total delta is the
reading**: 49 before the receipt, 49 after the passing arm, 81 after the
failing one. A broken bound cannot produce that sequence.

**32 matches the documented scaling exactly** — "32 where both children died
fatally, 4-8 where one failed non-fatally at exit 0".

#### NO RE-RUN TAKEN

`CLAUDE.md`'s re-run rule is at **`:3268-3280`** (not `:3241-3250`, which both
the task prompt and results 130 cite — see § D.8 and § D.12). It allows a
re-run "only if ALL of", and **two of its conditions fail**:

1. *"the failing assertion is task 113's stderr guard (not a rule, **not the
   returncode**)"* — the failing assertion **is** the returncode,
   `assert run.returncode == 0` at `:219`. The stderr guard (`assert not
   verdict`, `:226`) was never reached.
2. *"the child exited 0"* — both children exited **139**.

Conditions 3 and 4 are satisfied (the added line names `nvimgcodec` and a
primary context; the byte count, both sha16s, the added line and the NVRM
lines bounded to the window are all above), and that is not enough. **The gate
stands red at `sum-of-exits 2` and nothing publishes.** The re-run of this arm
with the engine stopped is **Ryan's**, per planning's ruling; this session may
not stop the engine and did not.


#### `ARTEFACTS` not touched

`tools/pytest_clock_shift.py` is not among this commit's eight files and its
`ARTEFACTS` frozenset still holds the same five test ids. Enrolling the replay
cases would be wrong for the reason results 130 already gives: they pass most
runs — **including once in this very receipt** — so enrolling them would red
every healthy sweep and silence the one instrument that sees the decoder losing
CUDA resources.

#### The flake tally row

Appended to `docs/results/130-phase-a-arming.md`'s tally as the **newest**
row, directly under the header, matching the table's seven columns and its
newest-first order. **Ryan's 2026-10-09 rows are untouched and not
duplicated.** The row carries: both case ids, `assert 139 == 0`, the 826 → 896
B stderr with both sha16s and the single added line, the 32 NVRM lines bounded
to the failing arm's own window with the kernel-line denominator and the
boot-total delta that disambiguates the passing arm's empty-denominator zero,
the receipt path with HEAD/TREE, **"NO RE-RUN TAKEN"** with the two conditions
that fail, and the within-receipt pass/fail pair.

**And the denominator this adds**, which is the thing the tally says is
missing: this receipt ran the replay arm **twice** — once clean, once fatal —
so it contributes **1 pass and 1 failure in one receipt**, and the event count
goes from seven to **eight** across 2026-09-28 → 2026-10-10 (13 days).

### E.2 The gates table

| gate | exit | window | counts |
|---|---|---|---|
| `lint` | **0** | 01:06:55Z → 01:06:58Z | `anchored-FAILED 0  anchored-ERROR 0`; ruff "All checks passed", shadow-lint "564 files clean" |
| `test` | **0** | 01:06:58Z → 01:14:11Z | `8084 passed, 20 skipped, 2 deselected, 1 xfailed` in 411.52 s; **replay arm `2 passed, 1 skipped` in 20.49 s** |
| `test-orders` | **2** | 01:14:11Z → 01:34:54Z | three orders, each `8084 passed, 20 skipped` (412.02 / 410.26 / 409.53 s); **trailing replay arm `2 failed, 1 skipped` in 5.10 s**, `anchored-FAILED 2` |
| `test-clock` | **2** | 01:34:54Z → 01:55:59Z | three offsets, **6 failures each**: the 5 known `ARTEFACTS` + one unexpected, `1 CALENDAR FINDING(S)` per offset. `anchored-FAILED 0` — **and that count is the WRONG check for a test-clock log**, whose expected state is five failures; the verdict is its own `--check` line (`CLAUDE.md:3241-3250`) |
| | **`sum-of-exits 4`** | | **RED.** `receipt.txt` **2,250 B** against a floor of 1,500 — printed first, because a missing or truncated receipt otherwise reads as a pass |

**The skip count moved from 22 to 20**, which is item C landing: two of the four
unreachable live skips became passes.

#### The test-clock SOURCE-mtime column

`four_gates.sh` copies `/tmp/test-clock.$d.log` with `cp -f` (no `-p`) and no
mtime check, so **the three copies share one stamp to the millisecond** and
cannot tell a fresh log from a stale one. The SOURCE mtimes are the
discriminating column:

| offset | SOURCE mtime BEFORE | SOURCE mtime AFTER | size | the COPY's mtime |
|---|---|---|---|---|
| +30 | 00:01:47.140289847 | **01:41:47.428885446** | 14,950 B | 01:55:59.659102369 |
| +180 | 00:08:38.478237130 | **01:48:51.188504344** | 14,951 B | 01:55:59.660734282 |
| +400 | 00:15:29.529083626 | **01:55:58.511238712** | 14,954 B | 01:55:59.662658244 |

All three SOURCE mtimes advanced, and they advance in the run order at ~7
minute intervals matching each offset's suite — so all three logs are **this**
run's. The three COPY stamps fall inside 3.6 ms of one another at the instant of
the `cp`, which is the blind field: on their own they would be identical for a
run that had reused a stale log.

### E.3 THE SECOND RED, AND IT IS NOT A CALENDAR FINDING AND NOT MINE

`test-clock` failed at all three offsets on **one** unexpected test:

```
tests/test_four_gates.py::test_DRIVEN_NEGATIVE_a_live_bound_over_a_quiet_window
tests/test_four_gates.py:196: AssertionError: and the window must hold OTHER
  lines, or this zero is a broken bound wearing the same face as a quiet box
  assert 0 > 0
   +  where 0 = int('0')
```

**It is not a calendar finding.** Read the test (`:185-197`): it finds the
**last** NVRM line in the journal, builds a window starting 60 s after it with
an **absolute `@epoch` bound**, asserts the window holds no NVRM lines, and
then asserts it holds **other** kernel lines — the denominator check, so a zero
cannot be a broken bound wearing a quiet box's face. **An `@epoch` bound is
immune to a clock shift**, which is why the failure is identical at +30, +180
and +400: the offset is irrelevant to it.
`tools/pytest_clock_shift.py --check` called it *"a literal the clock has
walked past"*, which is exactly `CLAUDE.md`'s own warning that *"CALENDAR
FINDING is its WORDING for any red it did not expect, not a diagnosis"*.

**It is not mine either, and that is PROVEN rather than asserted** — necessary,
because `tests/conftest.py` is in this commit and is shared by the whole suite:

| control | result |
|---|---|
| the test on a **clean worktree at `6dcbd1aa`** (origin/main, `git status` 0 lines, `perception.__file__` asserted inside that tree), **unshifted** | **PASSES** |
| the same, **at +30 days** | **PASSES** |
| the test on **my** tree, now | **PASSES** |

**THE MECHANISM, MEASURED.** The test is **time-dependent** and fails for a few
minutes after any NVRM burst on an idle box:

| | |
|---|---|
| last NVRM line | epoch `1791596092` = **2026-10-10T01:34:52Z** — **my own failing replay arm** |
| the window the test builds | starts `@1791596152` = **01:35:52Z** |
| kernel lines in it during the **+30** offset (→ 01:41:47) | **0** → `assert 0 > 0` fails |
| during **+180** (→ 01:48:51) | **0** → fails |
| during **+400** (→ 01:55:58) | **0** → fails |
| in the same window **now** | **2** → passes |

The `test-clock` gate began at **01:34:54Z, two seconds after that burst**, and
all three offsets ran inside the quiet stretch it opened. So the receipt's own
replay failure created the condition that reddened the next gate.

**This is a third instrument fault in the `four_gates` family, for gx10-2's
list** (after exit-0-on-red and the `cp -f` mtime blindness): a test that
asserts "the kernel has logged something since the last NVRM line" is **not a
property of the tree and not stable within a receipt**. The honest fix is for
it to pick a window that is known to contain lines — the since-boot span the
tool's own `nvrm_self_test` already uses — or to skip when the last NVRM line
is younger than the journal's own quiet period. Recorded, not fixed: it is
`four_gates`' own suite and gx10-2 owns that file next.

### E.4 `dirty-lines-after 1`, and it is mine

The receipt reads `dirty-lines-before 0` and **`dirty-lines-after 1`**. The one
line is `M docs/results/130-phase-a-arming.md` — **I appended the flake-tally
row at ~01:42Z, while the `test-clock` gate was still running.** That was
careless and is recorded rather than tidied away. It cannot have affected any
gate: `test-clock` runs `pytest -m "not replay" tests/` and nothing under
`tests/` reads `docs/results/`, the three offsets' own logs are accounted for by
their SOURCE mtimes above, and the **TREE tested is `22f59faa`**, the commit,
which the edit did not touch. The lesson stands anyway: a receipt's tree should
be still for the whole of it.

### E.5 The worktree receipt

| | |
|---|---|
| worktree | `/dev/shm/hx153/wt`, `git worktree add` off **`origin/main` `6dcbd1aa`** (fetched; it had moved from `ef6afea3`) |
| commit | **`d7aeec19`**, TREE **`22f59faa`** |
| diff | 8 files, **+1,115 / −47** |
| `PYTHONPATH` | built in its own statement over all four worktree `src` dirs; `body`, `brain`, `mind`, `perception` `__file__` all asserted inside `/dev/shm/hx153/wt` **from `sys.argv[1]`, never a literal**, before any verdict |
| `.pth` sha256 (first 16), **before and after, unchanged** | `ecf7a632328ca39b` body · `74a52cf07e20ad19` brain · `30109e33ee9b1501` mind · `52d413a589a5e3b7` perception |
| the live units | brain pid **2553393** and perception pid **2691971** at the start and at the end, `NRestarts=0` both — **nothing was restarted by this session** |
| `$HOME` | **96 % → 97 %** used during the session, 35 G free throughout. The disk moved the wrong way while we were discussing it. |
