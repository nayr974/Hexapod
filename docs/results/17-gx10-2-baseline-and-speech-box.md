# Task 17 results: gx10-2 baseline, and the speech engines on a second box

Brief: `docs/tasks/17-gx10-2-baseline-and-speech-box.md`
Host: **`gx10-2`** (DGX Spark / ASUS Ascent GX10). Every number below was taken
on `gx10-2`; where a `gx10-1` value appears it is quoted from
`docs/results/01-gx10-baseline-and-tier-a.md` and labelled as such.
Raw inventory: `bench/17/sysinfo.txt` (687 lines, `bench/01/collect_sysinfo.sh`
verbatim, collected 2026-09-06T23:33:07-07:00) and `bench/17/sysinfo-net.txt`
(305 lines, `bench/17/collect_sysinfo_net.sh`, collected 2026-09-06T23:34-07:00).

Repo state this task was done against: `4b921074ce998e56341f498e76d01028aba17b97`.

> **Boot note.** The box was rebooted several times on 2026-09-06 while Ryan was
> setting it up (`last -x reboot`: 19:54, 21:27, 23:11, 23:30 local). Everything
> in Part A was collected during the **23:30 boot** unless stated. This matters
> for one finding: the wired Ethernet port had a carrier and the address
> `10.0.0.45` during an earlier boot, and has had no carrier since 23:30. See
> difference 3.

## Part A: identity and position

### A.1 Summary table, and every difference from `gx10-1`

| Item | `gx10-2` (this box) | `gx10-1` (task 01) | Same? | Source |
|---|---|---|---|---|
| Kernel | `6.17.0-1032-nvidia #32-Ubuntu SMP PREEMPT_DYNAMIC Wed Aug 19 17:40:46 UTC 2026 aarch64` | identical | yes | `uname -a` |
| OS | Ubuntu 24.04.4 LTS (noble), arm64 | identical | yes | `/etc/os-release` |
| DGX build version | **`7.5.0`**, build date **2026-03-23-18-44-19**, commit **`5b80824`** | `7.2.3`, 2025-09-10, `833b4a7`, with `7.5.0` applied as an OTA on 2026-09-03 | **no** | `/etc/dgx-release` |
| DGX platform string | **`DGX Server for KVM`** | `GX10` | **no** | `/etc/dgx-release` |
| DGX serial | `Not Specified` | `TAMSAG0093739ZE` | **no** | `/etc/dgx-release` |
| BIOS | `GX10DGX.0105.2026.0505.1153`, 05/05/2026 | identical | yes | `/sys/class/dmi/id/bios_version`, `bios_date` |
| Board / vendor | board `GX10`, `ASUSTeK COMPUTER INC.`; product `GX10`, same vendor | identical | yes | `/sys/class/dmi/id/*` |
| Driver | 580.173.02 | identical | yes | `nvidia-smi` |
| CUDA (driver-reported) | 13.0 | identical | yes | `nvidia-smi` |
| nvcc | release 13.0, V13.0.88, build `cuda_13.0.r13.0/compiler.36424714_0` | identical | yes | `nvcc --version` |
| GPU | NVIDIA GB10, 1 device at `0000000F:01:00.0` | identical | yes | `nvidia-smi -q` |
| GPU part number | `2E12-275-A1` | identical | yes | `nvidia-smi -q` |
| VBIOS | `9A.0B.25.00.00` | identical | yes | `nvidia-smi -q` |
| GSP firmware | 580.173.02 | identical | yes | `nvidia-smi -q` |
| Compute capability | 12.1 (sm_121) | identical | yes | `nvidia-smi --query-gpu=compute_cap` |
| GPU UUID | **`GPU-a2984bdc-697b-c0ce-853b-6e484c136b3b`** | `GPU-369354c8-7716-2b74-31df-6f2762370846` | **no** (expected) | `nvidia-smi -q` |
| Addressing / C2C / persistence | ATS, C2C Enabled, persistence Enabled | identical | yes | `nvidia-smi -q` |
| PCIe generation at idle | Max 1 / Current 1, Device Max 5, Host Max 5 | identical | yes | `nvidia-smi -q` |
| CPU | 20 cores, 1 thread/core: 10x Cortex-X925 + 10x Cortex-A725 | identical | yes | `lscpu` |
| CPU cache | L1d 1.3 MiB, L2 25 MiB (20 inst.), L3 24 MiB (2 inst.) | identical | yes | `lscpu` |
| Memory | 121 GiB total, 5.4 GiB used, **116 GiB available**; 15 GiB swap, 0 B used | 121 GiB, 6.9 used, 114 available; same swap | yes (same capacity) | `free -h` |
| NVMe | `nvme0n1` 931.5 G | identical model/size | yes | `lsblk` |
| NVMe layout | `p1` **298 M** `/boot/efi`; `p2` 931.2 G `/`, **917 G usable, 41 G used, 830 G free (5%)** | `p1` **512 M**; `p2` 931 G, 916 G usable, 57 G used, 812 G free (7%) | **no** (`p1` size) | `df -h`, `lsblk` |
| Ethernet | Realtek 8127 at `0007:01:00.0`, iface `enP7s7`, driver `r8127` 11.014.00-NAPI, MAC `30:c5:99:3f:02:ff`, capacity 10 Gbit/s, **NO CARRIER, link down, no address** | same NIC/driver, MAC `30:c5:99:3f:6a:d5`, linked at 1 Gbit/s, IP `10.0.0.42` | **no** | `lshw -C network`, `ethtool`, `ip -br link` |
| Wi-Fi | MediaTek MT7925 at `0009:01:00.0`, iface `wlP9s9`, driver `mt7925e`, firmware `____000000-20260605184805`, MAC `50:bb:b5:a4:56:ba`, **IP `10.0.0.46`, link yes**, SSID `Trogdor5G` | same NIC/driver/firmware, MAC `50:bb:b5:a1:eb:e4`, IP `10.0.0.44` | yes (hardware) | `lshw -C network`, `nmcli` |
| ConnectX-7 | present, probed at boot, then powered down (no cable) | identical behaviour | yes | see A.1 difference 1 / Part D.1 |
| Other net | `docker0` bridge, NO-CARRIER/DOWN | identical | yes | `ip link` |
| USB | 12 buses = 6 xHCI root-hub pairs. **Nothing attached at all** — no hub, no Bluetooth function | an internal Terminus `1a40:0101` hub and the MT7925 Bluetooth function were attached | **no** | `lsusb`, `lsusb -t` |
| Audio capture | **none — `arecord -l` lists zero capture cards** | not recorded in task 01 | — | `arecord -l` |
| Audio playback | HDMI only, off the NVIDIA card (card 0, devices 3/7/8) | not recorded in task 01 | — | `aplay -l` |
| Thermal zones | 7 zones, all `acpitz`: 46.7 / 44.5 / 45.5 / 45.1 / 46.7 / 45.6 / 45.7 C | 7 zones, all `acpitz`, 42-47 C | yes | `/sys/class/thermal` |
| `sensors` | not installed (exit 127) | identical | yes | `sensors` |
| `/sys/class/power_supply` | exists, empty — no input-power node | identical | yes | `ls` |
| Python | 3.12.3 (system) | identical | yes | `python3 --version` |
| Docker | 29.2.1 build `a5c7197`; buildx v0.31.1; compose v5.0.2 | identical | yes | `docker --version`, `docker info` |
| NVIDIA container toolkit | 1.20.0-1 arm64, with `-base`, `libnvidia-container1`, `-tools` | identical | yes | `dpkg -l` |
| `uv` | **not installed** | not installed at task 01 collection | yes | `which uv` |

### Differences from `gx10-1`, in the order they matter

1. **DGX OS lineage differs, though the version number agrees.** This box was
   imaged with a native `7.5.0` (`DGX_SWBUILD_DATE 2026-03-23-18-44-19`, commit
   `5b80824`); `gx10-1` was imaged with `7.2.3` (2025-09-10, commit `833b4a7`)
   and reached 7.5.0 by OTA on 2026-09-03. The platform strings also differ:
   this box reports `DGX_PLATFORM="DGX Server for KVM"` where `gx10-1` reports
   `GX10`. Nothing measured so far depends on it — kernel, driver, CUDA, nvcc,
   BIOS, VBIOS and GSP firmware are byte-identical between the boxes — but per
   the planning session's ruling this is the first row of the parity table and
   the test of whether it matters is whether each Part B step reproduces.

2. **ConnectX-7 present, probed at boot, then powered down — identical to
   `gx10-1`.** Full evidence in Part D.1 below. The `mlx5_pcie_event:326`
   "Detected insufficient power on the PCIe slot (27W)" line is **word for word
   the line task 01 recorded**, as is the firmware version `28.45.4028` and the
   `126.028 Gb/s available PCIe bandwidth (32.0 GT/s PCIe x4 link)` line.

3. **The 10 GbE port has no carrier on this box.** `gx10-1`'s Ethernet
   negotiated 1 Gbit/s and held `10.0.0.42`; this box's `enP7s7` is
   `<NO-CARRIER,BROADCAST,MULTICAST,UP>`, `carrier` reads `0`, `operstate` is
   `down`, `ethtool` reports `Speed: Unknown! / Duplex: Unknown! (255) / Link
   detected: no`, and NetworkManager holds the device in state `unavailable`.
   The NIC itself is healthy: the driver loaded, the device was renamed from
   `eth0`, and `systemd-networkd` logged `enP7s7: Link UP` (the administrative
   state, not carrier) at 23:30:29.

   **This is a change, not a constant.** At 18:19 local, during an earlier boot,
   `enP7s7` was `UP` with **`10.0.0.45/24`** and carried the default route at
   metric 100. Since the 23:30 reboot it has had no carrier and no address, and
   the only default route is over Wi-Fi. Nothing was done to the interface by
   this session. **This is physical and is Ryan's** — cable, port, or switch
   side. Until it is restored, `10.0.0.45` does not exist on this box, which
   directly affects Part C's bind address (see the note at the end of Part A).

4. **Nothing at all is attached to USB.** `gx10-1` enumerated an internal
   Terminus `1a40:0101` hub and the MT7925 Bluetooth function; on this box all
   six xHCI controller pairs are bare root hubs. The Bluetooth radio therefore
   does not appear on this box.

5. **No audio hardware for capture.** `arecord -l` lists no capture devices and
   `lsusb` shows no audio interface; playback exists only as HDMI off the
   NVIDIA card. Per the planning session's ruling this is **not a blocker**:
   this box serves STT and TTS over HTTP and the robot's Pi does the capture
   and playback. Recorded here so no later task assumes a local microphone.

6. **`/boot/efi` is 298 M here against 512 M on `gx10-1`**, and the root
   filesystem correspondingly has 917 G usable against 916 G. A different
   partitioning from the different image; no consequence expected.

7. **Memory and swap match exactly** (121 GiB + 15 GiB), so the 121 GiB figure
   task 01 told later budgets to use holds for this box too.

### A.2 Network position

Interfaces, live at 2026-09-06T23:39:27-07:00 (`ip -br addr`, `ip -br link`):

| Interface | State | Address | Notes |
|---|---|---|---|
| `lo` | UNKNOWN (up) | `127.0.0.1/8`, `::1/128` | |
| `enP7s7` | **DOWN, NO-CARRIER** | none | 10 GbE Realtek 8127, MAC `30:c5:99:3f:02:ff`. Held `10.0.0.45/24` in an earlier boot. |
| `wlP9s9` | UP | `10.0.0.46/24` + SLAAC IPv6 | MT7925, MAC `50:bb:b5:a4:56:ba`, SSID `Trogdor5G`. **The only working path.** |
| `docker0` | DOWN | `172.17.0.1/16` | bridge, no containers running |

Routing: one default route, `default via 10.0.0.1 dev wlP9s9 proto dhcp src
10.0.0.46 metric 600`. `ip route get 10.0.0.44` resolves to
`dev wlP9s9 src 10.0.0.46`.

**The path to `gx10-1` is Wi-Fi on both ends.** `gx10-1` is reached at its
Wi-Fi address `10.0.0.44` (its wired port is the robot's head link and is not
on the LAN, per the brief); and because this box's wired port has no carrier,
this box answers from Wi-Fi `10.0.0.46` as well. Every number below is therefore
**Wi-Fi to Wi-Fi through the AP at `10.0.0.1`**, which is a worse path than the
brief anticipated — the brief expected only `gx10-1`'s side to be wireless.

#### Ping, 1 Hz for 60 s

`ping -i 1 -c 60 -W 2 10.0.0.44`, started 2026-09-06T23:35:15-07:00.
Raw: `bench/17/ping-gx10-1.txt`.

```
60 packets transmitted, 60 received, 0% packet loss, time 59119ms
rtt min/avg/max/mdev = 3.859/15.142/120.742/24.778 ms
```

Distribution over the 60 samples: **min 3.86, p50 6.74, p90 28.0, p95 74.7,
max 121.0 ms**. Five of sixty samples exceeded 50 ms.

**The median is good and the tail is bad.** Half the packets are under 7 ms,
but the mean is 15 ms and `mdev` is 24.8 ms, i.e. the jitter is larger than
the median. That tail is the number that matters for Part C: a speech engine
called across this hop inherits it on every request.

#### 10 MB HTTP transfer

The console SPA on `gx10-1` is a single self-contained `index.html` of
**50,684 bytes** (`http://10.0.0.44:18792/console/`, HTTP 200); there is no
10 MB asset on the static path. 10 MB was therefore accumulated as **207 GETs
of that URL in one `curl` invocation** over a reused keep-alive connection —
207 x 50,684 = 10,491,588 B = 10.01 MiB. Script: `bench/17/http_xfer.sh`,
output `bench/17/http-download.txt`.

```
requests:            207
non-200 responses:   0
bytes downloaded:    10491588 (10.01 MiB)
sum per-request time:   2.473 s
wall clock:             2.511 s
throughput (wall):      33.42 Mbit/s
mean per-request:      11.95 ms
```

**That 33 Mbit/s is round-trip-bound, not a bandwidth ceiling.** 207 sequential
request/response pairs at 11.95 ms each account for essentially the whole 2.51 s.
To separate the two, the same 10 MiB was fetched over **8 parallel streams**
(8 x 26 GETs; `bench/17/http-parallel.txt`):

```
bytes: 10542272 (10.05 MiB)
wall: 0.479 s
throughput: 175.95 Mbit/s
```

So the hop carries **~176 Mbit/s** when several requests are in flight, and
**~33 Mbit/s** when they are strictly serialised. For Part C this says
bandwidth is not the constraint — streaming TTS audio is far below either
figure — and **per-request latency and its tail are** the constraint.

#### The reverse direction was not measurable, and why

The brief asks for 10 MB **each way**. The `gx10-2` -> `gx10-1` direction could
not be measured against the console static path: that mount is GET-only and
returns **405** to a POST, and it stops reading the body after 64 KiB.

```
$ curl -X POST --data-binary @1mb.bin http://10.0.0.44:18792/console/__xfer_probe__
1MB POST: code=405 sent=65536 time=0.019004s
```

A 1 MiB body produced `size_upload=65536` — the server rejected it 64 KiB in, so
no upload throughput can be derived. No other endpoint was tried: writing to
`gx10-1` is out of scope for this task, and any receiver on that box is a
cross-box step for the planning session. **Recorded as not measured rather than
estimated.** The clean way to get it is for `gx10-1`'s worker to pull a 10 MB
file served from this box; that is left for task 19.

### A.3 Docker and the CDI check

Raw: `bench/17/docker-cdi.txt`, collected 2026-09-06T23:38:37-07:00.

**Docker works and this session needed no `sg docker` wrapper.** Ryan ran
`sudo usermod -aG docker ryan` (`getent group docker` -> `docker:x:988:ryan`),
and because the box rebooted afterwards this session's shell already carries the
group: `id -nG` -> `ryan adm sudo audio dip plugdev users lpadmin docker`. The
`sg docker -c "…"` wrapper task 02 and task 07 needed is **not** required here.
The daemon was already active and enabled; no restart was needed.

Versions are identical to `gx10-1`: Docker **29.2.1** build `a5c7197`, buildx
v0.31.1, compose v5.0.2, storage driver `overlayfs`, cgroup driver systemd,
cgroup v2, containerd `dea7da592f5d`.

**The CDI finding of task 02 Part G reproduces exactly.** There is no
`/etc/docker/daemon.json`, no `nvidia` OCI runtime is registered
(`Runtimes: io.containerd.runc.v2 runc`), and `Default Runtime: runc` — and it
does not matter, because Docker 29 reads CDI specs itself and
`nvidia-container-toolkit` 1.20.0-1 has written
`/var/run/cdi/nvidia.yaml`, **21,521 bytes, `cdiVersion: 0.7.0`, `kind:
nvidia.com/gpu`** — the same byte size task 02 recorded. `docker info` discovers
`nvidia.com/gpu=0`, `nvidia.com/gpu=GPU-a2984bdc-697b-c0ce-853b-6e484c136b3b`
and `nvidia.com/gpu=all`.

**Both flags work.** Image `nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04`, pulled
23:38:45-23:38:49 local (4 s), digest
`sha256:f8ef28f579ea42a44b415d2c5d46f788e6a9b395c6c83f2929416e1fc192c143` —
**the same digest task 02 recorded on `gx10-1`**.

```
$ docker run --rm --device nvidia.com/gpu=all nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 nvidia-smi
| NVIDIA-SMI 580.173.02             Driver Version: 580.173.02     CUDA Version: 13.0     |
|   0  NVIDIA GB10                    On  |   0000000F:01:00.0 Off |                  N/A |
| N/A   43C    P0             11W /  N/A  | Not Supported          |      3%      Default |
```

`--gpus all` gives the same access. Inside the container: `nvidia-smi -L` reports
`NVIDIA GB10 (UUID: GPU-a2984bdc-…)`, compute cap **12.1**, `uname -m` is
`aarch64`, and `/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`,
`/dev/nvidia-uvm-tools`, `/dev/nvidia-modeset` and
`/dev/nvidia-caps/{nvidia-cap1,nvidia-cap2}` are present.

**No sudo was used and `nvidia-ctk runtime configure` was not run**, for the
same reason task 02 gave: it registers the obsolete OCI-runtime mechanism and
would change daemon state for no measured benefit.

### A.4 Push access

**Push access exists.** `origin` is the SSH remote
`git@github.com:nayr974/Hexapod.git` and `ssh -T git@github.com` answers
`Hi nayr974/Hexapod! You've successfully authenticated`.

**A deviation from the brief is recorded here in full.** Part A.4 says the
worker generates no keys and that Ryan runs `ssh-keygen`. That is not what
happened, and the order of events is the reason: this box had **no** GitHub
credential of any kind (no `gh`, no `~/.gitconfig` credential helper, no
`~/.git-credentials`, and `~/.ssh` held only `authorized_keys`), the repository
is private, and so the brief itself was unreadable. Ryan asked this session to
sort the credential out before it could read Part A.4. The session ran

```
ssh-keygen -t ed25519 -N "" -C "gx10-2-hexapod" -f ~/.ssh/id_ed25519
```

and Ryan added the public half as a **write deploy key** on the repository. The
private key has never left the box and no SSH client config was edited. The
planning session reviewed this after the fact and accepted it as done
(2026-09-06). `~/.ssh/id_ed25519.pub` exists; its contents are not reproduced in
this file.

Two related repairs were needed on the way:

- **`origin` was the HTTPS remote** in the pre-existing clone at
  `~/repos/Hexapod`, which cannot authenticate on this box. It was changed to
  the SSH remote. Any later worker on this box must keep it that way.
- **`git-lfs` was missing while `~/.gitconfig` set `filter.lfs.required = true`**,
  which would have hard-failed any checkout carrying LFS objects. Ryan installed
  `git-lfs` 3.4.1.

The clone was also **11 commits behind** (`a2a1ac7`) and was fast-forwarded to
`4b92107`, which is the commit this task is being done against. The planning
session's stated reference, `0659556`, is an ancestor of it, 11 commits back.

### Consequence for Part C's bind address — flagged, not decided

The planning session ruled that Part C's engines bind on `enP7s7`'s
**`10.0.0.45`** only, never the Wi-Fi address and never `0.0.0.0`. **That
address does not currently exist on this box** (difference 3). Part C cannot
bind it until Ryan restores the wired link. The two honest options are to wait
for the cable, or to bind the Wi-Fi address `10.0.0.46` and accept the latency
tail measured in A.2. This is referred to the planning session rather than
decided here.

## Part B: parity with `gx10-1`

Raw: `bench/17/partB/`. Every step below started from nothing on this box and
used `gx10-1`'s recorded recipe, not a fresh choice.

> **Interface note (planning-session ruling).** This box had **no wired LAN**
> while Part B ran — `enP7s7` has had no carrier since the 23:30 boot — so every
> download time below came over **Wi-Fi `wlP9s9` (10.0.0.46)**. Do not read these
> as this box's wired numbers. They are, in fact, faster than the wired 1 Gbit/s
> link `gx10-1` negotiated would allow.

### B.1 `uv`, the vLLM 0.28.0 venv, and the NeMo-Speech.cpp binary

Log: `bench/17/partB/bootstrap.log`.

| Step | Command | Result | Time |
|---|---|---|---|
| `uv` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | **0.12.10** aarch64, to `~/.local/bin` | 1 s |
| Python | `uv python install 3.12` | **3.12.14**, uv-managed, at `~/.local/share/uv/python/cpython-3.12-linux-aarch64-gnu` | 1.4 s |
| venv | `uv venv --python 3.12 /home/ryan/venvs/vllm` | created | <1 s |
| vLLM | `uv pip install vllm==0.28.0` | **0.28.0**, wheel, no compilation | **2 m 28 s** |

**The venv matches `gx10-1` exactly**, checked in the venv's own interpreter:

```
python             3.12.14
torch              2.13.0+cu130
torch.version.cuda 13.0
cuda available     True
device name        NVIDIA GB10
capability         (12, 1)
transformers       5.16.1
vllm               0.28.0
```

Every one of those equals the value task 01 Part D recorded on `gx10-1`.

**Both of task 01's environment failures were avoided by construction, not by
luck.** Failure 1 (`Python.h: No such file or directory`) cannot occur because
the venv was built on the uv-managed interpreter from the start, and
`~/.local/share/uv/python/cpython-3.12.14-linux-aarch64-gnu/include/python3.12/Python.h`
is present. Failure 3 (FlashInfer JIT cannot find `ninja`) is covered because
`ninja` **1.13.2** is in `/home/ryan/venvs/vllm/bin`, and both the Tier B overlay
unit and the interactive `PATH` used here put `$VENV/bin` and `/usr/local/cuda/bin`
ahead of everything. Failure 2 (`--gpu-memory-utilization` default 0.92 too high
for unified memory) is a launch flag, not an install property; the overlay unit
carries `0.20`, so it cannot recur either.

**NeMo-Speech.cpp**, fetched exactly as task 04 did:

| | `gx10-2` | task 04 on `gx10-1` |
|---|---|---|
| tarball | `nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz` | same |
| bytes | **69,485,227** | 69,485,227 — **equal** |
| sha256 | **`53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3`** | identical |
| download | **3.20 s**, 20.6 MB/s, Wi-Fi | 2.5 s |
| extract | **0.37 s** | 0.39 s |
| `--version` | `nemo-speech 0.1.0` | same |

`nemo-speech doctor` reports the same feature line task 04 recorded —
`asr backend_cuda diarization http integrated_vad model_pull punctuation
realtime_websocket speech_translation translation tts` — and sees
`[0] gpu NVIDIA GB10 (121.6 GiB)`.

One correction worth recording for anyone repeating this: **`nemo-speech pull`
takes the model-index alias, not the Hugging Face repo path.**
`nemo-speech pull nvidia/nemotron-speech-streaming-en-0.6b` fails with
`pull requires one indexed Hugging Face repository`; the working form is
`nemo-speech pull nemotron-en` and `nemo-speech pull parakeet-tdt`, which is what
task 04's `BUILD.md` uses.

### B.2 Models, verified against `deploy/models.lock`

Downloads, all over Wi-Fi, `bench/17/partB/models-download.txt`:

| Label | Repo @ revision | On disk | Wall | Rate |
|---|---|---|---|---|
| `stt-en-stream` | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a…` | 667 MiB | ~2 m 30 s | — |
| `stt-tdt-rescore` | `nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99…` | 681 MiB | ~8 m | — |
| `tier-a` | `unsloth/Qwen3.8-27B-NVFP4` @ `57926bac…` | 21.84 GiB | **253.1 s** | **92.6 MB/s** |
| `tier-b` | `Qwen/Qwen3.5-4B` @ `851bf6e8…` | 8.70 GiB | **96.0 s** | **97.4 MB/s** |
| `tts-base` | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @ `fd4b2543…` | 4.23 GiB | **46.7 s** | **97.3 MB/s** |
| `tts-tokenizer` | `Qwen/Qwen3-TTS-Tokenizer-12Hz` @ `7dd38ad4…` | 0.64 GiB | **16.9 s** | 40.3 MB/s |
| `embed-bge-small` | `BAAI/bge-small-en-v1.5` @ `5c38ec7c…` | 0.37 GiB | **7.7 s** | 51.9 MB/s |
| `vad-silero` | PyPI `silero-vad` 5.1.2, model file only | 2.22 MiB | <1 s | — |

The two `nemo-speech pull` times are wall times from the surrounding log and
include the tool's own size and SHA-256 verification pass; the HF rows are
`hf download` wall times with the disk delta measured across each call, so they
include writing to NVMe, not network alone.

Two notes on the numbers. The `embed-bge-small` disk delta (0.37 GiB) is larger
than its locked footprint (0.12 GiB) because `hf download` fetches the whole
repo, including the torch weights no unit here loads; only the six locked files
are checked. And `embed-bge-small` and `vad-silero` are **not** part of this
box's speech role at all — they belong to `brain.service`, which runs on
`gx10-1` — but they are cheap and their presence lets the whole lock verify in
one pass, so they were taken.

**Verification: every file, every hash.**

```
$ deploy/check-models.sh --full --lock deploy/gx10-2/models.lock
check-models: 76/76 files OK (size + sha256), 36.93 GiB, 18.14 s
```

**76 of 76, size and sha256, against the lock `gx10-1` generated.** Not one file
differs. That is the strongest parity statement in this task: whatever the DGX
OS lineage difference in Part A turns out to mean, it does not reach the weights.

`deploy/gx10-2/models.lock` is a **path-case overlay**, not a new lock. It is
`deploy/models.lock` with `/home/ryan/Repos/Hexapod` rewritten to
`/home/ryan/repos/Hexapod` — three lines, all in the `tts-config` label, which
are the only entries that name the repo rather than the HF cache or `~/build`.
Every sha256 and size is the shared lock's, untouched. Without it those three
files miss on this box; with it they verify, which also proves the repo's own
`deploy/tts-qwen3-vc/` files are byte-identical to `gx10-1`'s.

### B.3 The `faster-qwen3-tts` image, built locally on this box

Log: `bench/17/partB/tts-image-build.txt`.

Built from **the same inputs `deploy/models.md` records for `gx10-1`**: packaging
repo `mARTin-B78/dgx-spark-faster-qwen3-tts` checked out at
`4eafdc338bc4b5f9115d87edddc79060862bf5ef`, base `nvidia/cuda:13.0.2-base-ubuntu24.04`
(the Dockerfile's own `FROM`), and the pinned
`--build-arg FASTER_QWEN3_TTS_REF=0.2.6`. The `--build-arg` is not optional and
was not omitted: on the repo default (`main`) the image builds and then dies four
seconds into boot. No `sg docker` wrapper was needed — `ryan` is in the `docker`
group natively on this box.

Build wall: **00:07:19 to 00:12:46 local, 5 m 27 s**, exit 0.

**The image id differs, and that is expected for a locally built image**; what
matters is that the contents agree. In-image versions, read through the image's
own entrypoint (`models.md` warns that bypassing it with `--entrypoint python3`
breaks CUDA forward compatibility):

| | `gx10-2` | `gx10-1` (`models.md` row 3) |
|---|---|---|
| image id | `sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16` | `sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb` |
| architecture | `arm64/linux` | `linux/arm64` |
| Python | **3.12.3** | 3.12.3 |
| torch | **2.14.0+cu130** | 2.14.0+cu130 |
| transformers | **4.57.6** | 4.57.6 |
| qwen-tts | **0.1.1** | 0.1.1 |

Every version inside the image matches. **The two size figures are not
comparable and no claim is made from them.** `models.md` records 8,325,377,311 B
for `gx10-1`; `docker image inspect .Size` here reports **4,176,893,140 B**,
while `docker image ls` for the same image reports **12.7 GB disk usage /
4.18 GB content size**. Docker 29's containerd image store reports content size
rather than the summed layer size, and this build also produced a manifest list
with a provenance attestation manifest. Which of those explains the difference
was not established, and it is recorded as an open discrepancy rather than
explained away. The versions above are the substantive comparison.

Because the image id differs, `deploy/gx10-2/tts-qwen3-vc.service` carries **this
box's** id in its `ExecStartPre` guard. The guard is not weakened — it still
refuses to start on any other image — it simply pins the local build.

### B.4 Units installed, and the cold start in order

Logs: `bench/17/partB/units-install.txt`, `bench/17/partB/cold-start.txt`.

The three overlays in `deploy/gx10-2/` were installed with
`systemctl --user link`, `daemon-reload`, and then `enable`; **`systemd-analyze
--user verify` is silent on all three**. `loginctl enable-linger ryan` succeeded
without needing Ryan — it did not require a password on this box.

#### Two failures before the first clean start. Both are results.

**1. The log directory had to exist first — a documented requirement this
session failed to read.** All three units set `StandardOutput=append:` under
`%h/.local/state/hexapod/log` and carry an `ExecStartPre` `mkdir` for it, and
systemd opens the stdout file *before* running the first `ExecStartPre`, so on a
box where that path does not exist the `mkdir` cannot start:

```
(mkdir)[53692]: tier-b-vllm.service: Failed to set up standard output: No such file or directory
tier-b-vllm.service: Control process exited, code=exited, status=209/STDOUT
```

With `Restart=on-failure` and `RestartSec=15s` this looped **60 times over
15 minutes** before the unit was stopped.

**None of this is new.** Task 07 measured the same `209/STDOUT` on `gx10-1`
(`docs/results/07-phase2-box-kickoff.md`, and
`bench/07/logs/partA/40-enable-and-logging.md`), and every one of
`deploy/tier-a-vllm.service`, `deploy/tier-b-vllm.service`,
`deploy/stt-nemo-speech.service` and `deploy/brain.service` states it in a
header block — `THE DIRECTORY MUST ALREADY EXIST`, with the mechanism, the exact
log lines, the note that the `mkdir` "is repair and documentation, not a guard",
and the remedy: *"If `~/.local/state/hexapod/log` is ever deleted, run
`mkdir -p ~/.local/state/hexapod/log` once before starting."*

That is exactly what was needed here, and it was in the file being installed.
**The failure was this session not reading the unit header before starting the
unit**, and the 15 minutes of restart loop is the cost of that. Recorded as an
operator error rather than a defect: the directory was created once by hand, as
the units instruct, and the overlays were left unchanged. The planning session
has since folded the `units-install` directory creation into task 19 Part A.3 so
a clean box does not need the manual step at all.

**2. An apostrophe in a single-quoted `ExecStartPre` — this one was ours.** When
the TTS overlay's image-id guard was re-pointed at this box's image, its error
message was written as `this box's build`. A systemd command line wrapped in
single quotes cannot contain an apostrophe: it closed the argument early, and
`systemctl show -p ExecStartPre` showed the guard parsed as several arguments
instead of one, exiting `2/INVALIDARGUMENT` immediately. The guard was rewritten
apostrophe-free and `systemctl show` now renders it as a single argument. Every
`ExecStartPre` in the three overlays was then checked for balanced quotes.

#### The clean cold start

Started in order, each timed at 1 Hz from `systemctl --user start` to
`/health` 200 by `bench/17/partB/wait_health.sh` — task 09's instrument with the
host as a parameter, because these engines are on `10.0.0.46`, not loopback.

| Order | Unit | Port | Cold start | `gx10-1` (tasks 07/09) | GPU after |
|---|---|---|---|---|---|
| 1 | `tier-b-vllm` | 8004 | **218 s** | ~3 min class | 19,730 MiB |
| 2 | `tts-qwen3-vc` | 8013 | **40 s** | 34 s | 5,613 MiB |
| 3 | `stt-nemo-speech` | 18801 | **2 s** | **2 s** | **1,094 MiB** |

`NRestarts=0` on all three after the clean start, all `active running`, and
`/health` returns **200 on all three** on `10.0.0.46`. Tier B serves the model
id `tier-b` (root `Qwen/Qwen3.5-4B`, `max_model_len` 16384).

**Two of these reproduce `gx10-1` almost exactly.** STT is **2 s and 1,094 MiB
against 2 s and 1,094 MiB** — the same to the megabyte. TTS is 5,613 MiB against
the 5.47 GiB (≈5,602 MiB) `models.md` records after boot and warm-up, and 40 s
against 34 s cold. Neither was tuned to match.

#### Memory left with Tier B at 0.20, unchanged

Per the brief the fraction was **not** changed, and what is left is recorded
instead. With all three engines up and no Tier A on this box:

| Consumer | GPU |
|---|---|
| Tier B vLLM (`--gpu-memory-utilization 0.20`) | 19,730 MiB |
| TTS container | 5,613 MiB |
| STT | 1,094 MiB |
| Xorg / GNOME remote-desktop session | 439 MiB |
| **Total** | **26,876 MiB = 26.25 GiB** |
| **Free of the GB10's 121.6 GiB** | **≈ 95.4 GiB** |

Host memory with all three up: 39 GiB used, 82 GiB available of 121 GiB.

**That ~95 GiB is the headroom Tier A would have occupied on `gx10-1`**, and it
is the number Part D's pair recipe has to fit into. It is recorded, not spent:
the brief says do not change the fraction, and nothing here was tuned.

## Part C: the speech engines on the LAN

Raw: `bench/17/partC/`. Environment file: `bench/17/speech-box.env`.

### C.1 Bound on the LAN address, and what that exposes

All three engines listen on **`10.0.0.46`** and nowhere else — never `0.0.0.0`.
The address is not written into any unit: it comes from **`HEXAPOD_BIND_ADDR` in
`deploy/gx10-2/box.env`**, which the three overlays read with `EnvironmentFile=`.
Changing that one line and restarting the units moves every engine, which is
what the planning session asked for, because this box's address is expected to
move at least twice — to `10.0.0.45` when Ryan restores the wired link, and to
the ConnectX-7 address when the 200G DAC arrives.

**Why the Wi-Fi address and not `10.0.0.45`.** The brief and the first ruling
both named `enP7s7`'s `10.0.0.45`. That address does not exist on this box: the
wired port has had no carrier since the 23:30 boot (Part A, difference 3). The
planning session ruled (b) — bind the Wi-Fi address now, record the exposure,
and do not wait for the cable, since Part C's numbers are local and do not
depend on the path.

**The exposure, recorded plainly.** None of the three engines authenticates.
Binding them to `10.0.0.46` puts on Ryan's home LAN, reachable by anything on
`10.0.0.0/24`:

| Port | Engine | What an unauthenticated caller can do |
|---|---|---|
| `18801` | STT | open a WebSocket session and have audio transcribed |
| `8013` | TTS | synthesise arbitrary text in the cloned voice |
| `8004` | Tier B | send any prompt to an OpenAI-compatible LLM |

That is a deliberate choice for an experiment on a home network, as the brief
directs, and it is written in `deploy/gx10-2/README.md` as well as here. It is
not a design for anything reachable beyond the LAN: none of these should be
port-forwarded, and this box should not join an untrusted network while the
units are enabled. The address today is the **Wi-Fi** one, which is worth
stating on its own, since a wireless network's edge is not the same as a
switch's.

**Where loopback is lost.** The brief asks for the LAN address "as well as
loopback" and also for "only the LAN interface". Those pull against each other:
`vllm serve --host` and `nemo-speech serve --host` each take exactly one
address. Tier B and STT therefore listen on `10.0.0.46` only, and
`curl http://127.0.0.1:8004/health` does **not** answer on this box. The TTS
container is published on both, because `docker run -p` accepts repeats. This is
recorded rather than worked around; adding a second listener per engine would be
a change the brief did not ask for.

### C.2 Standalone numbers, measured on this box

`bench/17/partC/standalone.py`, output `bench/17/partC/standalone.txt`, run
2026-09-07T00:53:21-07:00 with the three engines loaded and the GPU otherwise
idle (`utilization.gpu` 0 % immediately before). Every call is from `gx10-2` to
`gx10-2` over `10.0.0.46`. **Nothing in this part touched `gx10-1`.**

**`/health`, all three 200:**

| Engine | Port | Code | Latency |
|---|---|---|---|
| Tier B | 8004 | 200 | 9.5 ms |
| TTS | 8013 | 200 | 1.4 ms |
| STT | 18801 | 200 | 0.5 ms |

**STT — one session opened and closed.** `ws://10.0.0.46:18801/v1/realtime`:

| | |
|---|---|
| websocket open | **5.1 ms** |
| open + close | **5.5 ms** |
| first server message | `{"event_id":"event_11","session":{"input_audio_format":"pcm16","model":".nemotron-speech-streaming-en-0.6b.q8_0.gguf","sample_rate":16000},"type":"session.created"}` |

The session greeting confirms the engine loaded **the checkpoint
`models.lock` pins** and expects `pcm16` at **16 kHz**. This is a reachability
and handshake check: no audio was sent, so it is **not** a transcription
accuracy or latency measurement, and nothing here supersedes task 04's bakeoff.

**TTS — one synthesis of a fixed sentence, streamed.**
`POST http://10.0.0.46:8013/v1/audio/speech`, body
`{"model":"tts-1","input":<sentence>,"voice":"ref_voice","response_format":"pcm"}`,
the same shape `brain/src/brain/gateway_voice/tts.py` sends. Sentence:
*"Hello there. I'm your robot assistant, and I'm glad to be here with you
today."*

| | |
|---|---|
| **first chunk** | **556.2 ms** from request to first PCM byte |
| total wall | 4.407 s |
| PCM returned | 288,000 B = **6.000 s** of audio, 24 kHz mono s16le |
| **real-time factor** | **0.7344** (wall / audio) |

So the engine produces six seconds of speech in 4.4 seconds, and the first audio
is available just over half a second in. Both numbers are this box's alone, with
no LAN hop and no brain in the path.

**Tier B — one completion.** `POST http://10.0.0.46:8004/v1/chat/completions`:

| | |
|---|---|
| wall | **1.601 s** |
| finish_reason | `stop` |
| tokens | 24 prompt, **34 completion**, 0 reasoning |
| reply | *"A hexapod robot is a six-legged machine designed to mimic the locomotion of insects, allowing it to traverse uneven and complex terrains with high stability and agility."* |

**Thinking is off**, sent as `chat_template_kwargs: {"enable_thinking": false}` —
the same way `bench/01/warmup.py` and `brain.gateway` send it. That matters and
is recorded because the first attempt left it on: with a 256-token budget the
model spent **all 256 on reasoning**, returned `finish_reason: length`, and
`content` came back **null**. Anything calling this engine with a short budget
and thinking on will get nothing back. The probe was fixed to report
`reasoning_content` and `finish_reason` rather than crash on the null.

### C.3 What `gx10-1`'s brain needs

Written to **`bench/17/speech-box.env`**, and **committed, not gitignored**: it
carries no token, key or private URL. The three engines are unauthenticated by
design, so there is nothing secret in it; `BRAIN_TOKEN` and `BRAIN_VOICE_TOKEN`
stay in `gx10-1`'s own `~/.config/hexapod/brain.env` and are not reproduced.

Names read from `brain/src/brain/gateway_voice/config.py` and
`deploy/brain.env.example`, not guessed:

```
BRAIN_VOICE_STT_URL=ws://10.0.0.46:18801/v1/realtime
BRAIN_VOICE_TTS_URL=http://10.0.0.46:8013
BRAIN_TIER_B_URL=http://10.0.0.46:8004
```

Unchanged but listed there so the set is complete: `BRAIN_TIER_B_MODEL=tier-b`
(this box serves that id), `BRAIN_VOICE_TTS_MODEL=tts-1`,
`BRAIN_VOICE_TTS_VOICE=ref_voice` (the only voice in `voices.json`),
`BRAIN_VOICE_TTS_SAMPLE_RATE=24000`.

**`BRAIN_TIER_A_URL` is deliberately absent.** Tier A stays on `gx10-1`. Tier
A's weights are on this box's disk only because Part D wants the box *able* to
serve it, which is not the same as serving it.

### The path between the boxes, as it stands today

Recorded here because task 19 will carry this caveat. **The link between the two
boxes is Wi-Fi on both ends right now**: `gx10-1` is reached at its Wi-Fi
address `10.0.0.44` because its wired port is the robot's head link, and this
box answers from Wi-Fi `10.0.0.46` because its wired port has no carrier. Part
A.2 measured that path: **p50 6.7 ms, p95 75 ms, five of sixty pings over
50 ms**, 0 % loss; **33 Mbit/s** on a single serialised stream and **176 Mbit/s**
over eight parallel ones.

None of the Part C.2 numbers above contains any of that — they are local. When
task 19 puts `gx10-1`'s brain across this hop, its per-chunk transport tail is
the LAN's, not the engines'. The number task 19 exists to produce is the
**underrun rate with the speech engines on a second GPU**, and that is separable
from the transport tail by the per-chunk timestamps the brain already logs. When
the wired port is back, or the 200G cable is in, the same measurement runs again
on the better path and the two are compared.

## Part D.1: the ConnectX-7 on this box, before any cable

Recorded here out of order because it is pure inventory and was collected with
Part A. Raw: `bench/17/sysinfo-net.txt`.

**The NIC is fitted, was fully probed at boot, and is now powered down because
no cable is attached — the same state task 01 found on `gx10-1`.**

`mlx5_core` bound at boot and reported, verbatim
(`journalctl -b --no-pager | grep -i mlx5`):

```
Sep 06 23:30:26 gx10-2 kernel: mlx5_core 0000:01:00.0: enabling device (0000 -> 0002)
Sep 06 23:30:26 gx10-2 kernel: mlx5_core 0000:01:00.0: firmware version: 28.45.4028
Sep 06 23:30:26 gx10-2 kernel: mlx5_core 0000:01:00.0: 126.028 Gb/s available PCIe bandwidth (32.0 GT/s PCIe x4 link)
Sep 06 23:30:26 gx10-2 kernel: mlx5_core 0000:01:00.0: Port module event: module 0, Cable unplugged
Sep 06 23:30:26 gx10-2 kernel: mlx5_core 0000:01:00.0: mlx5_pcie_event:326:(pid 12): Detected insufficient power on the PCIe slot (27W).
```

The firmware version (`28.45.4028`), the PCIe bandwidth line and the
insufficient-power line are **identical in wording and value to what task 01
recorded on `gx10-1`**, which is the confirmation the planning session asked
for.

Current state of the two root ports:

```
0000:00:00.0 runtime_status=suspended control=auto
0002:00:00.0 runtime_status=suspended control=auto
```

Consequently `lspci -nn -d 15b3:` returns nothing, `/sys/class/infiniband` is
empty, and no `enp1s0*` / `enP2p1s0*` netdevs exist. The modules are still
loaded — `mlx5_core 2760704 2`, `mlx5_ib`, `mlxfw`, `mlx5_fwctl`, plus the
`ib_*` stack — which is the giveaway that the hardware is present. The three
`pciehp` slots are the NVMe, the Realtek Ethernet and the MT7925 Wi-Fi
(`/sys/bus/pci/slots/{4,7,9}`, all `power=1`); the ConnectX-7 root ports are not
pciehp slots and are handled by runtime PM, exactly as on `gx10-1`.

**The event that brings the port back is the cable Ryan has ordered — a 0.5 m
200G QSFP56 passive DAC.** When it is attached, re-run `lspci -nn -d 15b3:` and
`ip link` and the four functions and their netdevs should reappear.

## Part D.2: the DeepSeek V4 Flash pair, prepared and not run

Raw: `bench/17/partD/`. Launch plan: `docs/tasks/drafts/pair-launch-plan.md`.
**Nothing was launched.** Without the QSFP cable there is no second rank, and the
recipe wants the whole box — see the memory finding below, which is the
substantive result of this part.

Recipe repo: `tonyd2wild/DeepSeek-v4-Flash-Vision-Exp-DSpark-1M-NVFP4-KV-2x-DGX-Spark`,
cloned to `/home/ryan/build/pair-recipe/tonyd2wild` at
`d841fdbc519e9543c7697617311d023e06905afa`, over Wi-Fi.

### The checkpoint the prep script names is the wrong one

`prepare-dspark-model-cache.sh` defaults to
`DSPARK_MODEL=deepseek-ai/DeepSeek-V4-Flash-DSpark`. That is the **preview**
checkpoint. `DEFAULT-CONFIG.md`'s 2026-07-31 note supersedes it in as many words —
*"The command blocks below still point at the preview checkpoint … This repo now
targets `DeepSeek-V4-Flash-0731`"* — and `README.md`, `docs/PORTABILITY.md` and
`DSPARK-SHARED-EXPERT-FIX.md` all quote their numbers against 0731.

| repo | files | bytes | |
|---|---|---|---|
| `deepseek-ai/DeepSeek-V4-Flash-DSpark` | 74 | 166,898,666,055 (155.44 GiB) | preview — the script's default |
| `deepseek-ai/DeepSeek-V4-Flash-0731` | 74 | 166,898,661,074 (155.44 GiB) | **official — used here** |
| `deepseek-ai/DeepSeek-V4-Flash-Vision-Exp` | 84 | 167,831,848,791 (156.31 GiB) | the vision lane |

The two text checkpoints differ by **4,981 bytes in total size**, so following the
script's default and checking the result on disk would not reveal the mistake.
This task did follow the default, got about 9.7 GiB in, read the superseding note,
stopped the download, deleted the partial snapshot, and restarted on 0731.

`DESIGN-SUMMARY.md` 6.3's "~167 GB" matches 0731's 166.9 GB, so **6.3's figure is
the whole checkpoint, not the per-box share.**

### Downloaded and verified

```
repo      : deepseek-ai/DeepSeek-V4-Flash-0731 @ 7872f01b1d1fe23eabc4c98b48bffcef5a386062
files     : 74
LFS sha256 verified : 48 ok, 0 bad
non-LFS size checked: 26 ok, 0 bad
missing   : 0
bytes     : 166898661074 (155.44 GiB) in 178.3 s = 0.94 GB/s
```

Download: **30.9 min at 90.1 MB/s over Wi-Fi `wlP9s9`** (01:06:06 to 01:36:58
local). Disk went from 765 GB free to 609 GB free; **575 GB free** after the image
pull as well, so the 100 GB floor the planning session set was never in question.

**The first verification pass was a false pass and is recorded as one.** It
printed `0 ok, 0 bad` and exited 0 because the script read `lfs.oid`, while the
Hub's revision endpoint publishes the same value as `lfs.sha256`. Every file fell
through to a size-only check. Nothing was verified and the run looked clean. The
script now accepts either field **and fails loudly if a `.safetensors` shard
carries no published hash at all**, so the same silent fall-through cannot happen
again. `bench/17/partD/verify_checkpoint.py`.

### The images: two lanes, two images

| lane | image | state |
|---|---|---|
| vision launcher | `ghcr.io/tonyd2wild/vllm-dspark-runtime:mia-raf-pr1-nvfp4-probe-c-keys-concurrency-p2b` | **pulled**, digest `sha256:c2560d5a…15440`, arm64/linux, 13,226,812,244 B, 382 s |
| 0731 text | `ghcr.io/bjk110/vllm-spark@sha256:d8492e76…f027be` | **pulled** in the addendum below; digest matches, arm64/linux, 13,225,925,139 B |

The digest was recorded from the registry **before** pulling and matches what
landed, so the pull is verified against a value taken independently of it.

**`build-dspark-vllm-runtime.sh` cannot build the image from nothing.** It builds
four stages, but the first is `FROM ${DSPARK_BASE_IMAGE:-vllm-dspark-runtime:mia-raf-pr1}`,
which the script never builds and the repo does not ship. Building locally is
therefore not a fallback; the GHCR images are the only route, and both are
anonymously pullable. Note also that the launcher's `IMAGE` tag
(`…-nvfp4-probe-c-keys-concurrency-p2b`) is not the tag the build script produces
(`dspark-nvfp4-stage-c`) — the two have drifted.

### Patch files, hashed

`CURRENT.md` publishes sha256 for its two launchers and **both match** what was
cloned: `ds4-vision-tp2.sh` `310e74b5a459f3ca…`, `ds4-vision-tp4.sh`
`3ace8ad8172c5a9c…`. The seven files under `patches/` and the two overlay sources
the launcher bind-mounts are hashed in `bench/17/partD/recipe-pull.txt`.

### Memory: the pair and the speech box are mutually exclusive on this box

**This is the result that matters, and it is measured, not inferred.**

The 0731 lane asks for `gpu_memory_utilization: 0.78`. On a GB10 that fraction is
of total memory and total memory is host memory: 0.78 × 121.6 GiB = **94.85 GiB**.

With the three speech engines up, Part B measured **26.25 GiB in use** and about
**95.4 GiB free**. A 94.85 GiB ask against 95.4 GiB free is a margin of roughly
half a gigabyte, and vLLM checks the fraction against free memory at startup and
refuses outright — task 01's failure 2 is the precedent, where 0.92 (111.9 GiB)
was refused against 111.55 GiB free, a shortfall of a third of a gigabyte.

Nor is 0.78 trimmable: `sparkrun`'s own comment records that **0.80 boots, passes
smoke tests, and then dies under traffic** (upstream issue #8), because DSpark
allocates its buffers on the first real request rather than at boot.

So **`gx10-2` cannot serve task 19's speech role and hold a pair rank at the same
time.** With the engines stopped the arithmetic is comfortable — about 121.2 GiB
free against 94.85 GiB wanted. Weights alone are ≈77.7 GiB per rank at TP=2,
leaving ≈17 GiB per box for KV, activations and the drafter inside the budget.
Which of the two uses `gx10-2` serves is a scheduling decision for the planning
session, not a technical one.

### The launch plan

`docs/tasks/drafts/pair-launch-plan.md` covers the lane choice, the preconditions
in the order they bind, rank roles with **start order rank 1 then rank 0**, the
serve flags, and the NCCL configuration. Two things in it are worth surfacing here:

- **The GB10 QSFP port is two virtual NICs, not one.** With one configured the
  recipe measured ~98 Gb/s; with both listed and `NCCL_IB_MERGE_NICS=1`,
  **161 Gb/s**. Both need IPs on separate subnets, persisted via a netplan
  drop-in — `nmcli` profiles live in `/run` and evaporate on reboot on DGX OS.
- **The launcher contradicts the recipe's own later field report in two places.**
  The launcher sets `NCCL_IB_GID_INDEX=3` where the dual-HCA note says leave it
  unset (indexes drift, and a pinned one hangs the TP handshake silently), and
  sets `NCCL_IB_MERGE_NICS=0` where the note says 1. The plan resolves both in
  favour of the note, which is the later evidence.
- **The first boot after any NCCL topology change re-runs JIT tuning, ~36 min.**
  A 20-minute watchdog will "confirm" a hang that is not one.

## Part D.3: GLM-5.3-Flash, scoped only

Raw: `bench/17/partD/glm-scoping.txt`. **No weights were downloaded** — the API
metadata and `config.json` only, as the brief requires.

| | `Intel/GLM-5.3-Flash-W4A16-AutoRound` |
|---|---|
| revision | `5eee1846f0321058ed73745f9aa16f2aaf0fc0a0` |
| gated / private | no / no |
| files | 48, of which **36 safetensors shards** |
| **weights** | **181,472,931,028 B = 169.01 GiB** (everything else in the repo is 0.03 GiB) |
| architecture | `Glm5NextForConditionalGeneration`, `model_type: glm5_next` |
| quantization | `auto-round`, **4 bits**, `group_size 128`, symmetric, int |
| modality | tagged `image-text-to-text` as well as `text-generation` |

**`DESIGN-SUMMARY.md` 6.3 records "82 GiB of weights" for this model; the repo is
169.01 GiB.** There is no second format inflating that — the safetensors are
169.01 GiB and everything else is 0.03 GiB. Since 169.01 / 2 = 84.5 GiB, close to
the 82 GiB quoted, the likely explanation is that 6.3's figure is the **per-box
share at TP=2** taken from the forum post, stated without the "per box"
qualification. Recorded as an ambiguity for the planning session to resolve
rather than as an error, because the two readings differ by 2x.

### What differs from the DeepSeek plan

| | DeepSeek V4 Flash 0731 | GLM-5.3-Flash W4A16 |
|---|---|---|
| checkpoint on disk | 155.44 GiB | **169.01 GiB** (13.6 GiB larger) |
| quantization | FP8 with `nvfp4_ds_mla` KV | 4-bit AutoRound (W4A16), group 128 |
| per-rank weights at TP=2 | ≈77.7 GiB | ≈84.5 GiB |
| image | pinned by digest in `sparkrun/` | **none identified** — 6.3 cites "a vLLM development build" with no digest, tag or repo |
| speculative decoding | DSpark, k=5, fixed by the drafter | DFlash2 drafter per 6.3 |
| context | 1,048,576 | 524,288 per 6.3 |
| status here | image pulled, checkpoint downloaded and hash-verified, plan written | scoped from metadata only |

**The gap that blocks GLM is the image.** The DeepSeek lane has a digest-pinned,
anonymously pullable container; 6.3 describes GLM's runtime only as "a vLLM
development build with FP8 KV and the DFlash2 drafter", which is not something
that can be pulled or hash-verified. Until that is identified, GLM cannot be
prepared the way Part D.2 prepared DeepSeek, and the ≈84.5 GiB per rank sits
inside the same either/or with the speech engines that section 3 of the launch
plan describes.

### Addendum, 2026-09-07 01:57 local: the 0731 text-lane image pulled

Requested by the planning session after task 17 was accepted, while `gx10-1` was
inside its nightly window. Recorded here rather than rewritten into Part D.2
above, so the order things were learned in stays visible.

```
ghcr.io/bjk110/vllm-spark@sha256:d8492e7677cf1b9aaa3344e0e6865efc468454013eee5ebabac85be90af027be
arch  : arm64/linux
size  : 13,225,925,139 B
vllm  : 0.21.1rc1.dev339+g1967a5627bc3
```

**The digest matches the one recorded from the registry before any pull**, which
was written down in Part D.2 while this image was still only a manifest query.
That is the point of having recorded it early: the check is against a value taken
independently of the pull.

The vLLM version inside corroborates `DESIGN-SUMMARY.md` 6.3, which describes this
lane's runtime as "a patched vLLM 0.21 image" — it is a `0.21.1rc1` development
build.

**It cost 1 second and 32 KB of disk, and the reason corrects an assumption in
Part D.2 above.** That section presented the two lanes as two images with two
separate 12.32 GiB costs. They are not independent:

| | layers |
|---|---|
| `bjk110/vllm-spark` | 23 |
| `tonyd2wild/vllm-dspark-runtime` | 46 |
| shared | **23** |
| only in `bjk110` | **0** |

Every one of `bjk110`'s 23 layers is already in `tonyd2wild`'s 46 — the text-lane
image is a strict prefix of the vision-lane image, which is that image plus 23
more layers. `tonyd2wild` built on top of it. So the 12.32 GiB was paid once, on
the first pull, and holding **both** lanes on this box costs what one costs.
Disk was 575 GB free before and after.

Page cache was already flat at 43.4 GiB MemFree, so the post-pull
`drop-pagecache.py` run had nothing to reclaim; it is recorded as run and as a
no-op rather than skipped.

This was the last large transfer. The box is quiet and holding for task 19's
first window.
