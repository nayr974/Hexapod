# bench/07 — Phase 2 box kickoff

Raw output, scripts and logs for `docs/tasks/07-phase2-box-kickoff.md`.
Results are in `docs/results/07-phase2-box-kickoff.md`.

Three parts ran in parallel on `gx10-1` on 2026-09-06. Each owns its own
subtree and its own section below; append, do not rewrite someone else's.

| part | subject | logs |
|---|---|---|
| A | the units, for real | `logs/partA/` |
| B | the LAN path to the Reachy | `partB/` |
| C | the skeleton | `logs/partC.md`, `logs/partC/` |

## Part C: the skeleton

The `REWRITE-PLAN.md` section 4 layout as a `uv` workspace, `deploy/models.lock`
with a real hash for every model file the three units load, and a `Makefile`.

Full record: **`bench/07/logs/partC.md`**. Raw output: `bench/07/logs/partC/`
(`uv-sync.txt`, `pytest.txt`, `gen-models-lock.txt`,
`gen-models-lock-reverify.txt`, `check-models.txt`, `make.txt`).

Part C started, stopped, installed and edited **no unit**. `make units-install`
was run as `make -n` only, because Part A was installing units by hand at the
same time.

### Reproduce

```bash
cd /home/ryan/Repos/Hexapod

uv sync                              # 0.73 s; one .venv, all four packages
make test                            # 4 passed  (import smoke, one per package)
make lint                            # ruff, All checks passed
make models-check                    # 49/49 files, 35.40 GiB, 0.06 s, exit 0
make models-check-full               # + sha256 over 35.40 GiB, ~25 s, exit 0

# regenerate the lock from deploy/models.md's machine-readable manifest block:
uv run deploy/gen-models-lock.py -v          # ~20-25 s, verifies the 10 recorded hashes
uv run deploy/gen-models-lock.py --dry-run --no-hash   # instant, prints the lock

# see the check fail, without touching a real file:
python3 - <<'PY'
import pathlib
out=[]
for line in pathlib.Path("deploy/models.lock").read_text().splitlines():
    f=line.split("\t")
    if len(f)==7 and (f[4],f[5])==("tier-a","model.safetensors"): f[0]+=".MOVED"
    out.append("\t".join(f) if len(f)==7 else line)
pathlib.Path("/tmp/miss.lock").write_text("\n".join(out)+"\n")
PY
deploy/check-models.sh --lock /tmp/miss.lock ; echo "exit=$?"   # exit 1
```

`uv` is `~/.local/bin/uv`; it is not on a non-login `PATH`, which is why the
`Makefile` resolves it explicitly. Nothing here touches the system Python.

### The numbers, in one line each

- `uv sync`: 0.73 s, Python 3.12.14, pytest 9.1.1, ruff 0.16.6, `uv.lock`
  committed.
- `uv run pytest`: **4 passed**, exit 0 (an import-smoke test per package; a
  genuinely empty run would exit 5, which every caller reads as a failure).
- `gen-models-lock.py`: 49 files, **35.40 GiB in 19.80 s = 1.92 GB/s**; the
  four previously recorded hashes all verified; six computed for the first
  time, including Tier A's 22,568,192,096 B `model.safetensors` in 10.12 s.
- Every computed weight hash equals the HF blob filename it resolves to
  (Hugging Face names LFS blobs by sha256) — an offline cross-check against
  what the Hub served.
- `check-models.sh`: 0.06 s size-only, 23–25 s `--full`, exit 0; exit 1 with a
  named line per miss on a tampered lock, exit 2 with no lock.

## Part B: the LAN path to the Reachy

Everything is under `bench/07/partB/`. It is read-only against the robot: the
endpoint inventory was read out of `/home/ryan/Repos/RRRobot` (nothing imported,
nothing executed), and the only traffic sent to the Pi was ICMP, TCP connects,
and HTTP GETs on routes whose handlers are documented read-only. No POST, no
acting route, no SSH login, no WebSocket connect.

- `partB/endpoints.md` — the inventory. Every port and route with `file:line`,
  split read-only vs acting, plus a §7 addendum for what the live robot
  corrected. This is the durable output; it does not depend on the robot.
- `partB/probe.sh` — the whole measurement, one script, no sudo.
- `partB/logs/` — raw output, numbered by stage.
- `partB/README.md` — the per-file guide and the reasoning.

### Reproduce

```bash
cd /home/ryan/Repos/Hexapod
bash bench/07/partB/probe.sh              # address from partB/reachy-address.txt
bash bench/07/partB/probe.sh 10.0.0.43    # or pass one
```


**Task 07 review pass, before you re-run it:** `probe.sh` does NOT write
`22-neighbour-after-ping.txt`, `51-daemon-root.txt` or `52-http-roundtrip.txt`
— those came from ad-hoc commands the script does not contain, and the results
file quotes numbers from all three. It DOES overwrite `60-websocket.txt` and
`70-transfer.txt` with its own generic text, which predates the mDNS discovery
of `ws_path=/ws/sdk` and does not name it. Copy those five files aside, or fold
the ad-hoc commands into the script, before re-running.

It rewrites `partB/logs/` and skips a ping with a note if that interface's
`operstate` is not `up`, rather than emitting a misleading failure.

### The numbers, in one line each

- Discovery: `reachy-mini.local` → `10.0.0.43` by `avahi-resolve`, `getent` and
  a `_reachy-mini._tcp` record; `reachy.local` does not resolve. MAC
  `88:a2:9e:8d:20:f2` — **not** one of the five Raspberry Pi OUIs the brief
  listed, so an OUI scan of the subnet finds nothing.
- Ping, Wi-Fi `wlP9s9`, 60 packets: **0 % loss, p50 7.375 ms, p95 13.740 ms,
  max 110.000 ms**.
- Ping, Ethernet `enP7s7`: **not run** — no carrier all session (`nmcli` says
  `unavailable`). Needs a cable.
- TCP connect: `:8000` open (median 6.28 ms), `:22` open (7.59 ms), **`:8765`
  refused**, `:7860` refused.
- HTTP: the daemon's three read-only GETs all 200 (`time_total` 0.018–0.055 s);
  every rrrobot endpoint refused, because
  `GET /api/apps/current-app-status` → `null` — **the app was not running**.
- Throughput: **not possible**. No `iperf3` at either end, the camera frame that
  was to carry it needs the app, and the daemon serves nothing bigger than a
  4 KB page. Stand-in: 30 GETs of that page, `time_total` p50 21.81 ms —
  latency, not bandwidth.
- WebSocket: `ws://10.0.0.43:8000/ws/sdk` exists (found in mDNS TXT, not in the
  source) and was **deliberately not connected to** — it is the SDK control
  plane advertising `caps=…,motion`, and nothing readable on this box says what
  it does on connect. See `partB/logs/60-websocket.txt`.

Re-running `probe.sh` unchanged fills in the ping, TCP, HTTP and transfer rows
once Ryan starts the
app and plugs in Ethernet.

## Part A: the units

The three `deploy/*.service` units installed as user units, started for real,
fixed where they failed, and left running. Full record:
**`bench/07/logs/partA.md`**. Transcripts, unit diffs and the drivers are in
`bench/07/logs/partA/` — every file there is the verbatim output of the commands
quoted in it, produced by `partA/rec.sh`.

Part A stopped the two hand-started vLLM servers (Tier A PID 4086353 at gmu
0.45, Tier B PID 1176880) because the units need `:8000` and `:8004`. That is
the only change it made to the tiers. It touched nothing under `bench/01`–`06`
except to read, and to append to the two server logs the units were then
configured to write (`bench/01/logs/vllm-systemd.log`,
`bench/02/logs/vllm-b-systemd.log`).

**That is no longer true of the units, and those appends have been undone**
(`logs/partA/40-enable-and-logging.md`). All three units now write to
`~/.local/state/hexapod/log/<unit>.log`; the five tracked logs under
`bench/02`–`bench/05` that a running service had appended to were restored with
`git checkout`, and the two untracked `*-systemd.log` files were copied to
`~/.local/state/hexapod/log/<unit>.pre-move.log` and deleted. `git status
--short bench/01 … bench/06` is empty, and `git status --short bench/` shows
only this task's own untracked `bench/07/`.

### Reproduce

```bash
cd /home/ryan/Repos/Hexapod

# the log directory the units write to. IT MUST EXIST BEFORE A UNIT STARTS:
# systemd opens the log file before the first ExecStartPre, so the mkdir the
# units carry cannot create it (status 209/STDOUT if it is missing).
mkdir -p ~/.local/state/hexapod/log

# install (idempotent; the units in deploy/ are the source of truth)
make units-install        # cp deploy/*.service ~/.config/systemd/user + daemon-reload

# start at boot (under linger). Not tested from an actual boot, only from start.
systemctl --user enable tier-a-vllm tier-b-vllm tts-qwen3-vc

# does the user manager have the docker group? (it does not, before a reboot)
systemd-run --user --pipe --wait --quiet id
systemd-run --user --pipe --wait --quiet /usr/bin/docker ps
systemd-run --user --pipe --wait --quiet /usr/bin/sg docker -c "/usr/bin/docker ps"

# the whole chain, one command, barriers do the ordering  (~310 s)
bash bench/07/logs/partA/cold-start-run3.sh      # detached-safe; writes 11-*.txt
bash bench/07/logs/partA/cold-start-run4.sh      # the same run after the logging
                                                # move; writes 41-*.txt, and times
                                                # each stop as well as each start
#   or by hand:
systemctl --user start tier-a-vllm tier-b-vllm tts-qwen3-vc
bash bench/07/logs/partA/wait_health.sh 8000 "$(date +%s)" tier-a 480

# stop, reverse order
systemctl --user stop tts-qwen3-vc tier-b-vllm tier-a-vllm

# Tier A restart under a live Tier B and TTS  (~191 s)
bash bench/07/logs/partA/restart-tier-a.sh
#   NB: that script's own watch loop samples :8000 too early and breaks at t+0;
#   13-restart-tier-a.txt is the corrected measurement. Fix the loop before
#   trusting its output, or poll for :8000 to go 000 first.

# the CUDA-context OOM, with numbers: run 2's driver plus the 1 Hz sampler
bash bench/07/logs/partA/cold-start-run2.sh      # writes 10-*.txt and 10-*.tsv
```

`bench/07/logs/partA/cold-start-network-down.sh` is the run that tried to take
the interfaces down first. It runs detached with a watchdog that restores the
network unconditionally, because taking the box's only link down cuts the
session driving it. On this box every `nmcli` call in it is refused by polkit,
so it degrades to a normal cold start and says so.

### The numbers, in one line each

- `loginctl enable-linger ryan`: **succeeded silently**, no polkit prompt.
- Cold start of the whole chain from **one** `systemctl --user start`, barriers
  ordering it: **310 s** total — tier-a **178 s**, tier-b **274 s** (96 s of its
  own), tts **310 s** (36 s of its own).
- Stop in reverse: **1 s / 3 s / 6 s**, `MemFree` 3.5 → 99.6 GB, GPU released.
- Edits needed: **tier-a 0, tier-b 0, tts 2** (`sg docker` wrapper; a page-cache
  drop before the container's CUDA context). Diffs with the verbatim failure:
  `logs/partA/unit-diffs/`.
- The TTS CUDA-context OOM: `MemFree` **1.06–1.51 GiB** at both failures,
  **2.57 GiB** at the one that worked, `MemAvailable` **26–27 GiB** throughout.
  With the fadvise drop: `MemFree` 1.0 → **27.7 GiB** in one second, 0 retries.
- Tier A restart under a live chain: **191 s** away; Tier B and TTS **200 on all
  68 samples**, never touched, Tier B kept its stale **11.33 GiB / 303,104 tok /
  18.50x** pool; the new Tier A got **34.23 GiB / 976,213 tok / 14.90x**.
- **The network could not be taken down** (`nmcli` refused, verbatim in
  `logs/partA/09-cold-start-network-down.txt`); every cold start above ran with
  the network up. Ethernet `enP7s7` had no carrier all session, same as Part B
  found.
- Left running by Part A: tier-a MainPID 828526 `:8000`, tier-b 825360 `:8004`,
  tts-qwen3-vc 827207 `:8013`, all `/health` 200, `free -h` 101 GiB used /
  `MemFree` 1.0 GiB. **Superseded by the follow-up pass below.**

### Follow-up: enabled, and the logging moved out of `bench/`

Same day, after Part A. Full record: **`logs/partA/40-enable-and-logging.md`**;
diffs in `logs/partA/unit-diffs/*.edit-logging.diff`; the re-measured cold start
in `logs/partA/41-cold-start-run4.txt` from `logs/partA/cold-start-run4.sh`.

- `systemctl --user enable tier-a-vllm tier-b-vllm tts-qwen3-vc`: three symlinks
  created in `~/.config/systemd/user/default.target.wants/`, all three
  **`enabled`**. **Not rebooted**, so the boot path is still unmeasured.
- Logging: all three units now `append:%h/.local/state/hexapod/log/<unit>.log`,
  with `ExecStartPre=/bin/mkdir -p %h/.local/state/hexapod/log` first in each
  chain. Tier A and Tier B came off `bench/01|02/logs/`; the TTS unit came off
  `journal`, so its container output is no longer in `journalctl`.
- Measured before writing the edit: **`%h` expands in a unit file** but is
  refused as "not absolute" by `systemd-run -p`; and **the `mkdir` cannot create
  its own log directory** — systemd opens the log file before the first
  `ExecStartPre`, so a missing directory fails the unit at `status=209/STDOUT`
  and names `mkdir` as the culprit. Create it once by hand.
- `make units-install` did the copy (and closed the review pass's two-comment
  drift: `deploy/` and `~/.config/systemd/user/` are byte-identical again).
  `systemd-analyze --user verify` on all three: exit 0.
- `bench/` restored: five tracked logs under `bench/02`–`bench/05`
  `git checkout`-ed after `git diff --numstat` proved them append-only (4,211
  inserted, 0 deleted); the two untracked `*-systemd.log` files copied to
  `~/.local/state/hexapod/log/<unit>.pre-move.log` and deleted, the copies proved
  complete against the live processes' open fds (119,071 = 119,071 and
  91,408 = 91,408 bytes). `git status --short bench/01 … bench/06` empty.
- Stop in reverse, timed: **6 s / 3 s / 3 s**, `MemFree` 8.19 → 31.94 →
  96.53 GB, ports free, container gone, `free -h` 102 GiB → 4.7 GiB used.
- Cold start run 4, one command, same instrument as run 3: tier-a **192 s**,
  tier-b **297 s**, tts **335 s**, **total 335 s**, `NRestarts` 0/0/0 — against
  run 3's 178 / 274 / 310. **+25 s is inside every per-engine band already
  measured** and nothing in the edit touches the load path. The fadvise drop
  still fires (`MemFree` 1.73 → 25.2 GiB in the second before the fork) and its
  output is now in `tts-qwen3-vc.log` instead of the journal.
- Left running: tier-a MainPID **881698** `:8000`, tier-b **884817** `:8004`,
  tts-qwen3-vc **886773** `:8013`, all `enabled`, `NRestarts=0`, `/health` 200,
  KV pools 34.42 GiB / 981,674 tok and 12.67 GiB / 338,890 tok.
