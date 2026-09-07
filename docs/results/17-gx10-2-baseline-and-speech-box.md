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
