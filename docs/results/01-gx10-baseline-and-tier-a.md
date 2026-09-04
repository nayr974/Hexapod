# Task 01 results: GX10 baseline and Tier A LLM

Brief: `docs/tasks/01-gx10-baseline-and-tier-a.md`
Host: `gx10-1` (DGX Spark / ASUS Ascent GX10, serial `TAMSAG0093739ZE`)
Raw inventory: `bench/01/sysinfo.txt`, produced by `bench/01/collect_sysinfo.sh`
at 2026-09-04T06:40:30Z. Every number in Part A comes from that file unless a
command and time are given inline.

## Part A: system inventory

Source: `bench/01/sysinfo.txt` (678 lines, collected 2026-09-04T06:40:30Z).
One value was collected separately and is marked below.

### Summary

| Item | Value | Source |
|---|---|---|
| Kernel | `6.17.0-1032-nvidia #32-Ubuntu SMP PREEMPT_DYNAMIC Wed Aug 19 17:40:46 UTC 2026 aarch64` | `uname -a` |
| OS | Ubuntu 24.04.4 LTS (noble), arm64 | `/etc/os-release` |
| DGX OS build | `DGX_SWBUILD_VERSION 7.2.3`, build date 2025-09-10, commit `833b4a7`, platform `GX10` | `/etc/dgx-release` |
| DGX OTA version | `7.5.0`, applied Thu Sep 3 20:19:27 UTC 2026 (the day before collection) | `/etc/dgx-release` |
| BIOS | `GX10DGX.0105.2026.0505.1153`, dated 05/05/2026 | `cat /sys/class/dmi/id/bios_version /sys/class/dmi/id/bios_date`, run 2026-09-04T07:02:59Z, in `bench/01/sysinfo-net.txt` |
| Board / vendor | board_name `GX10`, board_vendor `ASUSTeK COMPUTER INC.`; product_name `GX10`, sys_vendor `ASUSTeK COMPUTER INC.` | `cat /sys/class/dmi/id/{board_name,board_vendor,product_name,sys_vendor}`, same run |
| Driver | 580.173.02 | `nvidia-smi` |
| CUDA (driver-reported) | 13.0 | `nvidia-smi` |
| CUDA toolkit | 13.0.3 (`cuda-toolkit-13-0` 13.0.3-1) | `/usr/local/cuda/version.json`, `dpkg -l` |
| nvcc | release 13.0, V13.0.88, build `cuda_13.0.r13.0/compiler.36424714_0`, built 2025-08-20 | `nvcc --version` |
| GPU | NVIDIA GB10, Blackwell, brand "NVIDIA RTX", 1 device at `0000000F:01:00.0` | `nvidia-smi -q` |
| GPU part number | `2E12-275-A1` (board part number N/A) | `nvidia-smi -q` |
| VBIOS | `9A.0B.25.00.00` | `nvidia-smi -q` |
| GSP firmware | 580.173.02 | `nvidia-smi -q` |
| Compute capability | **12.1** (sm_121), name `NVIDIA GB10` | `nvidia-smi --query-gpu=compute_cap,name --format=csv`, run 2026-09-04T06:46:48Z |
| GPU UUID | `GPU-369354c8-7716-2b74-31df-6f2762370846` | `nvidia-smi -q` |
| Addressing / C2C | Addressing Mode `ATS`, GPU C2C Mode `Enabled`, persistence mode Enabled | `nvidia-smi -q` |
| CPU | 20 cores, aarch64, 1 thread/core, 1 NUMA node: 10x Cortex-X925 (1378-3900 MHz) + 10x Cortex-A725 (338-2808 MHz), both r0p1. Frequency boost disabled. | `lscpu` |
| CPU cache | L1d 1.3 MiB / L1i 1.3 MiB (20 inst.), L2 25 MiB (20 inst.), L3 24 MiB (2 inst.) | `lscpu` |
| Memory | 121 GiB total, 6.9 GiB used, 114 GiB available at collection; 15 GiB swap, 0 B used | `free -h` |
| NVMe | `nvme0n1` 931.5 G, Phison PS5027-E27T PCIe4 NVMe (DRAM-less), rev 01, at `0004:01:00.0` | `lsblk`, `lspci` |
| NVMe layout / free | `p1` 512 M `/boot/efi`; `p2` 931 G `/`, 916 G usable, 57 G used, **812 G free (7%)** | `df -h`, `lsblk` |
| USB | 12 buses = 6 xHCI controllers, each a USB 2.0 (480M) + USB 3.x (20000M/x2) root-hub pair. Attached: an internal Terminus Technology `1a40:0101` 4-port hub on bus 003, and IMC Networks `13d3:3608` Wireless_Device (the MT7925 Bluetooth function, driver `btusb`, 3 interfaces) on bus 011. The other four controller pairs are bare root hubs with nothing plugged in. | `lsusb`, `lsusb -t` |
| Ethernet | Realtek 8127 at `0007:01:00.0`, iface `enP7s7`, driver `r8127` 11.014.00-NAPI, MAC `30:c5:99:3f:6a:d5`, **capacity 10 Gbit/s, currently linked at 1 Gbit/s full duplex**, autoneg on, twisted pair, IP `10.0.0.42`. Advertised: 10/100/1000/10000bt-fd. | `lshw -C network`, `lspci`, `ip link` |
| Wi-Fi | MediaTek MT7925 at `0009:01:00.0`, iface `wlP9s9`, driver `mt7925e` (in-kernel, driverversion `6.17.0-1032-nvidia`), firmware string `____000000-20260605184805`, MAC `50:bb:b5:a1:eb:e4`, IP `10.0.0.44`, link yes | `lshw -C network`, `lspci` |
| Wi-Fi AP mode | **Yes.** Supported interface modes: managed, AP, AP/VLAN, monitor, P2P-client, P2P-GO, P2P-device | `iw list` |
| Other net | `docker0` bridge present, NO-CARRIER/DOWN | `ip link` |
| Python | 3.12.3 (system) | `python3 --version` |
| Docker | 29.2.1 build `a5c7197`, Engine Community; buildx v0.31.1, compose v5.0.2 | `docker --version`, `docker info` |
| NVIDIA container toolkit | `nvidia-container-toolkit` 1.20.0-1 arm64, with `-base`, `libnvidia-container1`, `libnvidia-container-tools` all 1.20.0-1 | `dpkg -l` |
| `uv` | not installed at collection time | `which uv` -> exit 1 |

### GPU telemetry: what `nvidia-smi -q -d POWER,TEMPERATURE,CLOCK` reports

Available:

- **Power draw: yes.** Average 10.41 W, instantaneous 11.08 W at idle (with the
  GNOME session running, see note below). The `nvidia-smi` table shows `10W / N/A`.
- **Temperature: partly.** GPU Current Temp 40 C; GPU T.Limit Temp **56 C**.
- **Clocks: yes.** Graphics/SM 2405 MHz current, Video 2060 MHz; applications and
  default applications clocks 2418 MHz; **max Graphics/SM/Video 3003 MHz**.

Not available (all report `N/A`):

- Every power limit: Current, Requested, Default, Min and Max Power Limit. There
  is no cap to read and none to set.
- Power Samples block (`Not Found` for duration, count, max, min, avg).
- GPU Memory Power Readings and Module Power Readings (both average and
  instantaneous).
- GPU Shutdown / Slowdown T.Limit, GPU Target Temperature, Memory Current Temp,
  Memory Max Operating T.Limit. GPU Max Operating T.Limit reports `0 C`.
- Memory clock (all fields), SM and Memory clock sample histories, Max Customer
  Boost Clocks, Clock Policy / Auto Boost.
- **No fan reading anywhere.** The `nvidia-smi` table Fan column is `N/A`, and
  there is no fan field in the query output.
- Memory-Usage in the `nvidia-smi` table reads `Not Supported` (unified memory);
  Inforom is `N/A` throughout, including the Power Management Object.

### Host thermal and power sensors

- `/sys/class/thermal`: **7 zones, all type `acpitz`** (zone0..zone6), reading
  46.6 / 42.9 / 43.9 / 42.9 / 46.6 / 42.2 / 43.1 C at collection. No zone names
  beyond `acpitz`, so no labelled SoC/board mapping.
- `/sys/class/hwmon`: three nodes.
  - `hwmon0` `acpitz` - `temp1_input` .. `temp7_input` (the same 7 zones).
  - `hwmon1` `nvme` - `temp1_input`/`temp2_input` with labels, crit/max/min/alarm.
  - `hwmon2` `mt7925_phy0` - `temp1_input` (Wi-Fi PHY).
- **No `sensors` binary** - `sensors: command not found` (exit 127); `lm-sensors`
  is not installed.
- **`/sys/class/power_supply/` exists but is empty** - no battery, no AC/PD
  supply node, so the `uevent` loop failed (exit 1).
- **No node reports input power.** Nothing on this box exposes wall or USB-C PD
  input watts. Part B and Part C therefore need Ryan's external meter for
  anything beyond GPU-domain watts.

### Note: the box was not headless during collection

A GNOME desktop session was running throughout and was left alone, because it is
Ryan's remote access path. `nvidia-smi` shows three processes on the GPU:

| PID | Process | GPU memory |
|---|---|---|
| 40974 | `/usr/lib/xorg/Xorg` (G) | 163 MiB |
| 41064 | `/usr/bin/gnome-shell` (G) | 17 MiB |
| 42621 | `gnome-remote-desktop-daemon` (C+G) | 446 MiB |

That is ~626 MiB of GPU memory and some share of the 10.41 W idle draw and the
2% GPU utilisation. The brief's Part B calls for a headless idle baseline; this
session is a known, deliberate deviation and any idle number must be read with
it in mind.

### PCIe slots, DMI and log access

Collected 2026-09-04T07:02:59Z into `bench/01/sysinfo-net.txt`.

- **`/sys/bus/pci/slots/` lists three pciehp slots, all powered:**

  ```
  /sys/bus/pci/slots/4/ address=0004:01:00 power=1
  /sys/bus/pci/slots/7/ address=0007:01:00 power=1
  /sys/bus/pci/slots/9/ address=0009:01:00 power=1
  ```

  Slot 4 is the Phison NVMe, slot 7 the Realtek 8127 Ethernet, slot 9 the
  MediaTek MT7925 Wi-Fi — matching the `pciehp: Slot #4 / #7 / #9` lines in
  `journalctl`. **The ConnectX-7 root ports (`0000:00:00.0`, `0002:00:00.0`) are
  not pciehp slots**; they are handled by the platform `cx7-pcie-hotplug`
  (`MTKP0001:00`) driver and runtime PM instead, which is why the CX7 does not
  show up here either. See difference 1.

- **DMI was read from sysfs, not `dmidecode`.** `sudo -n dmidecode` was not run:
  `sudo` on this box requires a password and per `CLAUDE.md` no privileged step
  was taken unattended. The BIOS and board values in the summary table come from
  `/sys/class/dmi/id/*`, which is world-readable and needs no privilege.

- **`dmesg` is not readable unprivileged** on this kernel:
  `dmesg: read kernel buffer failed: Operation not permitted` (exit 1), so
  `dmesg | grep -i -E "mlx|connectx|qsfp|hotplug|pciehp"` returned nothing. Every
  kernel-log quotation in this file therefore comes from
  `journalctl -b --no-pager`, which `ryan` can read via `systemd-journal` group
  membership. An empty `dmesg` grep on this box is **not** evidence of absence —
  that is exactly what produced the incorrect original ConnectX-7 finding.

### Differences from expectation

Expectation from `DESIGN-SUMMARY.md`: 128 GB unified, 20-core Arm, Blackwell
sm_121, 4 USB-C, 10 GbE, ConnectX-7, Wi-Fi 7.

1. **ConnectX-7 present but not enumerated with no QSFP cable attached
   (powered down by the `cx7-pcie-hotplug` driver).** *Corrected: the earlier
   reading of this section, "ConnectX-7 does not appear at all", was wrong.* The
   NIC is fitted and was fully probed at boot; it is powered off afterwards
   because no cable is plugged in, which is why `lspci` and `ip link` show
   nothing. Evidence, all from `bench/01/sysinfo-net.txt` (collected
   2026-09-04T07:02:00Z, with a second block at 2026-09-04T07:02:59Z):

   - `mlx5_core` bound **four** functions at boot, two per root complex
     (`0000:01:00.0`, `0000:01:00.1`, `0002:01:00.0`, `0002:01:00.1`), each
     reporting the same firmware and link
     (`journalctl -b --no-pager | grep -i mlx5`):

     ```
     Sep 04 05:30:52 gx10-1 kernel: mlx5_core 0000:01:00.0: firmware version: 28.45.4028
     Sep 04 05:30:52 gx10-1 kernel: mlx5_core 0000:01:00.0: 126.028 Gb/s available PCIe bandwidth (32.0 GT/s PCIe x4 link)
     ```

   - Each function then reported no cable and low slot power:

     ```
     Sep 04 05:30:52 gx10-1 kernel: mlx5_core 0000:01:00.0: Port module event: module 0, Cable unplugged
     Sep 04 05:30:52 gx10-1 kernel: mlx5_core 0000:01:00.0: mlx5_pcie_event:326:(pid 12): Detected insufficient power on the PCIe slot (27W).
     ```

   - Four netdevs were created and renamed, then went down:
     `enp1s0f0np0`, `enp1s0f1np1` (from `0000:01:00.0/.1`) and `enP2p1s0f0np0`,
     `enP2p1s0f1np1` (from `0002:01:00.0/.1`), e.g.
     `mlx5_core 0000:01:00.0 enp1s0f0np0: renamed from eth0` and
     `mlx5_core 0002:01:00.0 enP2p1s0f0np0: Link down`.

   - A platform hot-plug driver then removed them
     (`journalctl -b --no-pager | grep -i -E "connectx|qsfp|pciehp|hotplug"`):

     ```
     Sep 04 05:30:53 gx10-1 kernel: cx7-pcie-hotplug MTKP0001:00: PCIe hotplug driver initialized successfully
     Sep 04 05:30:53 gx10-1 kernel: cx7-pcie-hotplug MTKP0001:00: Hotplug enabled
     Sep 04 05:31:08 gx10-1 kernel: cx7-pcie-hotplug MTKP0001:00: Cable removal
     ```

     followed by `E-Switch: Unload vfs` / `Disable` / `cleanup` on all four
     functions, the last at `05:31:07`.

   - The two root ports are now runtime-suspended, so the endpoints below them
     do not enumerate
     (`for d in 0000:00:00.0 0002:00:00.0; do cat /sys/bus/pci/devices/$d/power/runtime_status; done`):

     ```
     0000:00:00.0 runtime_status=suspended control=auto
     0002:00:00.0 runtime_status=suspended control=auto
     ```

   - Consequently `lspci -nn -d 15b3:` returns **nothing** (empty output),
     `/sys/bus/pci/devices/` lists only the two bridges `0000:00:00.0` and
     `0002:00:00.0` with no `:01:00.x` children, `/sys/class/net` has no
     `enp1s0*`/`enP2p1s0*`, and `/sys/class/infiniband` is empty. The modules are
     still loaded (`lsmod | grep mlx`: `mlx5_core 2760704 2`, `mlx5_ib`,
     `mlxfw`), which is the giveaway that the hardware was there.

   So the box **does** have the ConnectX-7 that `DESIGN-SUMMARY.md` section 6
   assumes for the 200G direct cable between the two GX10s. It reappears when a
   QSFP cable is attached; the driver powers the slot down when it is not.
   **Ryan will confirm the QSFP ports physically** — plug a cable and re-run
   `lspci -nn -d 15b3:` and `ip link` to see the four functions and their
   netdevs come back.

2. **The 10 GbE port is linked at 1 Gbit/s.** Confirmed with `ethtool` in
   `bench/01/sysinfo-net.txt` (collected 2026-09-04T07:02:00Z). `ethtool enP7s7`
   advertises 10GbE but negotiates 1 Gbit/s, and the link partner only offers up
   to 1000baseT:

   ```
   netlink error: Operation not permitted
   Settings for enP7s7:
   	Supported link modes:   ... 1000baseT/Full 10000baseT/Full 2500baseT/Full 5000baseT/Full
   	Link partner advertised link modes:  10baseT/Half 10baseT/Full
   	                                     100baseT/Half 100baseT/Full
   	                                     1000baseT/Half 1000baseT/Full
   	Speed: 1000Mb/s
   	Duplex: Full
   	Auto-negotiation: on
   	Link detected: yes
   ```

   The `netlink error: Operation not permitted` line is `ethtool` run
   unprivileged; it is harmless — the tool falls back to the ioctl path and the
   settings below it are complete and valid.

   The link partner advertises nothing above 1000baseT, so this is the **switch
   or cable side**, not the box. `ethtool -i enP7s7`:

   ```
   driver: r8127
   version: 11.014.00-NAPI
   firmware-version:
   bus-info: 0007:01:00.0
   ```

   `firmware-version` is empty for this driver. Still **not diagnosed** — no
   switch-side check and no renegotiation attempt.

3. **The four USB-C ports are all empty.** Six xHCI controller pairs enumerate,
   but the only attached devices are an internal Terminus `1a40:0101` hub (bus
   003) and the MT7925 Bluetooth function (bus 011, `btusb`). The remaining four
   controller pairs - which correspond to the four external USB-C ports - present
   as bare root hubs with nothing enumerated. Consistent with the expected port
   count; nothing is plugged in yet.
4. **PCIe link to the GPU reports Gen1.** `nvidia-smi -q` GPU Link Info: PCIe
   Generation Max 1, Current 1, Device Current 1, **Device Max 5**, Host Max 5.
   This is the **idle power state**, not a fault - the link trains down when the
   GPU is parked and comes back up under load. It should be re-read during Part D
   or Part E to confirm Gen5 under load.
5. **Memory reads 121 GiB, not 128 GB.** Expected: 128 GB is the marketing
   figure; 121 GiB usable after firmware/carveout is the normal presentation. Plus
   15 GiB of swap. Noted so later memory budgets use 121 GiB, not 128.
6. **CPU and GPU match expectation.** 20 Arm cores as 10x Cortex-X925 + 10x
   Cortex-A725, and compute capability 12.1 (sm_121) Blackwell, both as
   `DESIGN-SUMMARY.md` says. Note `Frequency boost: disabled` on the X925 cluster.
7. **Wi-Fi 7 part confirmed, radio generation not verified.** The chip is a
   MediaTek MT7925 (a Wi-Fi 7 / 802.11be part) on `mt7925e`, and AP mode is
   supported. No 6 GHz / EHT capability dump was taken, so "Wi-Fi 7 in practice on
   this AP" is unverified.
8. **No power-input telemetry of any kind.** `DESIGN-SUMMARY.md` reasons about
   240 W and 140 W USB-C PD input; the box reports nothing about its own input.
   `/sys/class/power_supply/` is empty and every `nvidia-smi` power *limit* field
   is N/A. Part C will have to rely on Ryan's meter, `dmesg`, and observed
   throttling behaviour rather than a reported cap.
9. **Firmware is newer than the base image.** Base DGX OS build is 7.2.3 (dated
   2025-09-10) with OTA 7.5.0 applied 2026-09-03, one day before collection. The
   community idle-power figure of ~22 W in `DESIGN-SUMMARY.md` is tied to a
   firmware update; this box is on 7.5.0, which should be recorded alongside any
   Part B idle number.

### Blocked / not run

- **`docker run --rm --gpus all <cuda image>` was NOT run.** The Docker client
  works but the daemon refuses the socket: `permission denied while trying to
  connect to the docker API at unix:///var/run/docker.sock`. User `ryan` is not in
  the `docker` group and `sudo` requires a password, so this could not be resolved
  from an unattended session. The NVIDIA container toolkit is installed (1.20.0-1)
  but **GPU-in-container has not been demonstrated on this box**. This blocks the
  NGC vLLM container route in Part D.
  **Needs Ryan:** `sudo usermod -aG docker ryan` (then a new login session).
- **`sensors` not run - `lm-sensors` is not installed** (`command not found`,
  exit 127). Installing it needs `sudo` with a password, and per `CLAUDE.md` no
  system change was made without asking. The sysfs hwmon nodes above are what is
  available today; `lm-sensors` would only relabel them, since there are no
  additional chips registered.
- **`uv` was not present at collection time** (`which uv` exit 1). Part D needs a
  virtual-environment tool per `CLAUDE.md`; installing `uv` is a user-local
  install and is not blocked, just not done yet.
- **The 10 GbE link speed was not diagnosed** - `ethtool enP7s7` and
  `ethtool -i enP7s7` were read unprivileged (see difference 2), but no
  switch-side check and no renegotiation attempt were made.
- **`sudo -n dmidecode` was not run** (sudo needs a password); DMI values come
  from `/sys/class/dmi/id/*` instead.
- **`dmesg` could not be read unprivileged** (`Operation not permitted`);
  `journalctl -b` was used for all kernel-log evidence.
- **The ConnectX-7 was not brought back up.** Doing so needs a QSFP cable
  attached, which is Ryan's physical step; no attempt was made to force the
  runtime-suspended root ports awake (that would be a power-management change,
  which `CLAUDE.md` forbids without asking).
- **Idle baseline was in progress** during this write-up, so no heavy command was
  run; the only command executed for this section beyond the archived collection
  was the single `nvidia-smi --query-gpu=compute_cap,name --format=csv` at
  2026-09-04T06:46:48Z.

## Part B: idle baseline

### Method

| Item | Value |
|---|---|
| Sampler | `bench/01/idle/sample.sh` (bash, no sudo, sysfs + `nvidia-smi` only) |
| Command | `bash bench/01/idle/sample.sh 900 bench/01/idle/idle.csv` |
| Interval | 10 s |
| Requested duration | 900 s (15 min) |
| Process start | 2026-09-04T06:47:13Z (`ps -o lstart -p 83793`) |
| First sample | 2026-09-04T06:47:23Z |
| Last sample | 2026-09-04T07:02:14Z |
| Process exit | 2026-09-04T07:02:23Z (polled with `kill -0 83793`) |
| Samples | 89 (`python3 bench/01/idle/summarize.py bench/01/idle/idle.csv` → `samples: 89`) |
| Raw CSV | `bench/01/idle/idle.csv` (90 lines incl. header, `wc -l`) |
| Pre-run state | `bench/01/idle/pre.txt` |
| Telemetry survey | `bench/01/idle/nodes.txt` |

**What was running.** Per `bench/01/idle/pre.txt` (captured 2026-09-04T06:46:33Z):

- No inference engine, no vLLM, no container. The GPU held only the GNOME
  remote-desktop stack: `/usr/lib/xorg/Xorg` 163 MiB, `/usr/bin/gnome-shell`
  17 MiB, `/usr/libexec/gnome-remote-desktop-daemon` 446 MiB — about 630 MiB
  total (`nvidia-smi` process table). That session is Ryan's remote access path
  and was deliberately left alone, so this is the idle cost of the box *as it is
  actually run*, not a bare-metal idle floor.
- No physical display: `nvidia-smi -q | grep -i display` → `Display Attached: No`,
  `Display Active: Disabled`. "Headless" in this run means no monitor, not no
  desktop session.
- `gnome-shell` was the top CPU consumer at 44.1 % (`ps aux --sort=-%cpu`), which
  is what keeps `load1` near 2 and `cpu_busy_pct` near 6 % throughout.

### Results

All rows below are from `bench/01/idle/idle.csv`, n = 89 samples. Commands are
run from the repo root.

| Metric | Min | Mean | p50 | Max | Command |
|---|---|---|---|---|---|
| GPU power (W) | 9.75 | 10.16 | 10.07 | 10.94 | min/mean/max: `python3 bench/01/idle/summarize.py bench/01/idle/idle.csv`; p50: `tail -n +2 bench/01/idle/idle.csv \| cut -d, -f2 \| sort -n \| awk '{a[NR]=$1} END{print (NR%2)?a[(NR+1)/2]:(a[NR/2]+a[NR/2+1])/2}'` |
| GPU temp (°C) | 41 | 41.40 | 41 | 43 | `python3 bench/01/idle/summarize.py bench/01/idle/idle.csv` |
| GPU SM clock (MHz) | 2405 | 2405 | 2405 | 2405 | `tail -n +2 bench/01/idle/idle.csv \| cut -d, -f4 \| sort -n \| uniq -c` → `89 2405` |
| GPU util (%) | 0 | 1.056 | 0 | 5 | `tail -n +2 bench/01/idle/idle.csv \| cut -d, -f5 \| awk '{s+=$1;n++} END{printf "mean=%.3f n=%d\n",s/n,n}'` |
| NVMe temp (°C) | 37.85 | 39.02 | — | 39.85 | `tail -n +2 bench/01/idle/idle.csv \| awk -F, '{sn+=$14; if($14>mn)mn=$14; if(NR==1\|\|$14<xn)xn=$14; n++} END{printf "%.2f %.2f %.2f\n", xn/1000, sn/n/1000, mn/1000}'` (node `/sys/class/hwmon/hwmon1/temp1_input`, `name=nvme`) |
| Wi-Fi temp (°C) | 42.00 | 42.20 | — | 45.00 | same awk on field 15 (node `/sys/class/hwmon/hwmon2/temp1_input`, `name=mt7925_phy0`) |
| load1 | 0.49 | 2.00 | 1.91 | 4.56 | `python3 bench/01/idle/summarize.py bench/01/idle/idle.csv` |
| cpu_busy_pct | 3.64 | 7.26 | 5.32 | 21.04 | `python3 bench/01/idle/summarize.py bench/01/idle/idle.csv` (computed from `/proc/stat` deltas over each 10 s interval) |

**SM clock: it never dropped.** All 89 samples read exactly 2405 MHz — the same
value `nodes.txt` recorded before the run. `uniq -c` over the column yields a
single bucket (`89 2405`). The GB10 holds its SM clock pegged at boost even at
0 % utilisation and ~10 W; there is no idle downclock visible through
`nvidia-smi --query-gpu=clocks.sm`. Power, not clock, is what moves at idle.
This is an idle box sampled 89 times; Part E's loaded runs do see brief dips to
2366–2398 MHz in their 1 Hz samples. The two readings are different conditions,
not a contradiction.

**GPU utilisation** is not a flat zero: 51 samples at 0 %, 30 at 2 %, 6 at 4 %,
2 at 5 % (`tail -n +2 bench/01/idle/idle.csv | cut -d, -f5 | sort -n | uniq -c`).
That residual is the remote-desktop compositor, not background compute.

**acpitz zones**, all seven, mean and max in °C. One command produced the whole
block:

```
tail -n +2 bench/01/idle/idle.csv | awk -F, '{for(i=7;i<=13;i++){s[i]+=$i; if($i>m[i])m[i]=$i} n++} \
  END{for(i=7;i<=13;i++) printf "zone%d mean=%.2f max=%.2f\n", i-7, s[i]/n/1000, m[i]/1000}'
```

| Zone | Mean (°C) | Max (°C) |
|---|---|---|
| `thermal_zone0` | 44.07 | 52.80 |
| `thermal_zone1` | 42.65 | 46.60 |
| `thermal_zone2` | 43.10 | 49.30 |
| `thermal_zone3` | 42.72 | 46.70 |
| `thermal_zone4` | 43.48 | 52.80 |
| `thermal_zone5` | 43.29 | 44.80 |
| `thermal_zone6` | 43.60 | 46.40 |
| all zones pooled | 43.27 | 52.80 |

All seven are `type=acpitz` and are the same sensors as `hwmon0` `temp1..temp7`
(`bench/01/idle/nodes.txt`). Zones 0 and 4 are the hottest pair and both hit
their 52.80 °C maximum on the final sample, 07:02:14Z — see the contamination
note below.

### Telemetry limitations

From `bench/01/idle/nodes.txt`, collected 2026-09-04T06:46:20Z:

- **No fan RPM node anywhere.** `find /sys -name 'fan*_input'` returned nothing,
  and `nvidia-smi --query-gpu=fan.speed --format=csv` returns `[N/A]` on GB10.
  Fan speed cannot be logged on this box at all.
- **No input-power or board-power node.** `find /sys/class/hwmon -name 'power*_input'`
  returned nothing and `/sys/class/power_supply` is empty. `power.limit` and
  `enforced.power.limit` are both `[N/A]`. The 10 W figure above is
  `nvidia-smi power.draw` — the **GPU power domain only**. The box cannot report
  its own input or wall power.
- **`nvidia-smi memory.used` reports `[N/A]` on GB10** because host and GPU
  memory are unified; `sample.sh` records the column as `NA` for all 89 rows.
  Memory has to come from `free -h` or the `nvidia-smi` process table instead.
- **`lm-sensors` is not installed** and was not installed (no sudo, no system
  package changes per `CLAUDE.md`). Every temperature here is read straight from
  sysfs.

### Fan behaviour

**No fan RPM node exists on this box** (see above), so nothing about fan speed
can be recorded from software. The only available assessment is audible, and
that needs Ryan physically in the room with the box.

Audible fan at idle (Ryan to fill in): ______________________

### Wall watts (Ryan's external meter)

The box cannot report input power, so these must come from the meter on the
adapter. Blank until Ryan records them.

| Time into run | Wall watts |
|---|---|
| minute 5 (≈06:52Z) | ______ W |
| minute 10 (≈06:57Z) | ______ W |
| minute 15 (≈07:02Z) | ______ W |

### Firmware / OS version at the time of this run

From `/etc/dgx-release`, quoted in `bench/01/idle/pre.txt`:

| Field | Value |
|---|---|
| `DGX_SWBUILD_VERSION` | 7.2.3 |
| `DGX_SWBUILD_DATE` | 2025-09-10-13-50-03 |
| `DGX_COMMIT_ID` | 833b4a7 |
| `DGX_OTA_VERSION` | 7.5.0 |
| `DGX_OTA_DATE` | Thu Sep 3 20:19:27 UTC 2026 |
| Driver / CUDA | 580.173.02 / CUDA 13.0 (`nvidia-smi`, `pre.txt`) |

**The community ~22 W idle figure is not comparable to the 10 W here.** The
brief cites ~22 W idle after the firmware update; that is a **wall** measurement
taken at the adapter, and it includes the CPU complex, LPDDR, NVMe, Wi-Fi, the
10 GbE and ConnectX-7 NICs, the fan and PSU losses. The 10.16 W mean reported
above is `nvidia-smi power.draw`, the **GPU power domain only**, on a box with no
input-power telemetry of any kind. The two numbers measure different things and
must not be compared or reconciled. Confirming or refuting the ~22 W figure on
this box requires Ryan's wall meter — the blanks in the table above.

### Note: the last ~2 minutes look contaminated

`cpu_busy_pct` steps up sharply from 07:00:23Z onward and stays there to the end
of the run, while `load1` climbs to 4.33 on the final sample:

```
tail -n +2 bench/01/idle/idle.csv | awk -F, '{tag=($1<"2026-09-04T07:00:23")?"pre":"tail"; \
  c[tag]+=$17; l[tag]+=$16; p[tag]+=$2; n[tag]++} \
  END{for(t in n) printf "%s n=%d cpu_busy_mean=%.2f load1_mean=%.2f gpu_pw_mean=%.2f\n", t, n[t], c[t]/n[t], l[t]/n[t], p[t]/n[t]}'
→ pre  n=77 cpu_busy_mean=6.07 load1_mean=2.01 gpu_pw_mean=10.10
→ tail n=12 cpu_busy_mean=14.92 load1_mean=1.97 gpu_pw_mean=10.56
```

The last twelve samples (07:00:23Z–07:02:14Z) average 14.92 % CPU busy against
6.07 % over the preceding 77, and the hottest acpitz reading of the whole run
(52.80 °C, zones 0 and 4) lands on the final sample at 07:02:14Z. A `uv`
environment install and a model download were started near the end of the
15-minute window and are the most likely cause. Treat the last two minutes as
contaminated. The clean 77-sample window 06:47:23Z–07:00:13Z gives GPU power
min 9.75 / mean 10.10 / p50 10.04 / max 10.94 W, GPU temp mean 41.30 °C, load1
mean 2.01, `cpu_busy_pct` mean 6.07 %, hottest-zone mean 43.66 °C and max
50.20 °C — the GPU-power figure is essentially unchanged (10.10 vs 10.16 W), so
the headline idle wattage stands; only the CPU and thermal tails are affected.

## Part C: 28 V power test

**Not run: requires Ryan at the box (adapter swap).** Recorded per `CLAUDE.md`;
steps 1–5 of the brief remain open.

Stock adapter state at the time of Part B: no `/sys/class/power_supply` nodes,
and `nvidia-smi -q -d POWER` reports all power limits `N/A` (see Part A), so the
box cannot self-report input power. Part C will depend on Ryan's PD analyser /
wall meter and on `dmesg`/`journalctl` at boot.

## Part D: Tier A serving

Full record with every log line, command and timestamp:
`bench/01/vllm/ladder.md` (the ladder and its failures) and
`bench/01/vllm/scoping.md` (what was chosen, before anything was downloaded).
Reproduction scripts: `bench/01/vllm/serve.sh`, `check.sh`, `probe.py`.
Server logs: `bench/01/logs/vllm-step{1..7}.log`,
`bench/01/logs/vllm-step1-attempt{1,2,3}-FAILED-*.log`, `bench/01/logs/vllm-final.log`.
All times UTC, 2026-09-04.

### Runtime: native `uv` venv, not a container

The brief asks for NVIDIA's vLLM build for DGX Spark first. **That path is
blocked on this box**, for the reason already recorded in Part A: the Docker
client works but the daemon refuses the socket —

```
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

(`bench/01/sysinfo.txt`, `docker info`, 2026-09-04T06:40:30Z). User `ryan` is not
in the `docker` group and `sudo` needs a password, so no image could be pulled or
run from an unattended session.

The container was scoped anyway (`scoping.md` 2.1, registry metadata read over
the network): `nvcr.io/nvidia/vllm:26.08-py3` **does** have an arm64 manifest
(11.71 GB compressed, digest `sha256:d049bead397430803a...`, `isPublic: true`,
`canGuestPull: true`, so no NGC key), and it ships **vLLM 0.27.1** on torch
2.14.0a0 / CUDA 13.4.1. Recorded status: **blocked, not run — cross-check
pending Ryan adding `ryan` to the docker group** (`sudo usermod -aG docker ryan`,
then a new login session). `RUNTIME=docker` exists in `serve.sh` and is
documentation only until then. Note also (`scoping.md` 2.2) that the brief's
assumption that `vllm/vllm-openai` is x86-only is now false — it has arm64
manifests — so there are two container cross-checks available once Docker works.

Everything below therefore ran on the native path, and the PyPI wheel there
(0.28.0) is newer than the container's 0.27.1.

| Thing | Value | Source |
|---|---|---|
| vLLM | **0.28.0**, PyPI `cp38-abi3-manylinux_2_28_aarch64` wheel, **no compilation** | `uv pip install vllm==0.28.0` |
| torch | **2.13.0+cu130** (a CUDA 13 aarch64 build); `torch.cuda.get_device_capability() == (12, 1)`, device name `NVIDIA GB10` | venv python |
| CUDA toolkit | 13.0, `nvcc` V13.0.88 | `nvcc --version` |
| Driver | **580.173.02** | `nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv` |
| transformers | 5.16.1 | uv resolution |
| Python | **3.12.14, uv-managed** at `/home/ryan/.local/share/uv/python/cpython-3.12-linux-aarch64-gnu` — the system 3.12.3 could not be used (no `Python.h`, failure 1 below) | `uv python install 3.12` |
| venv | **`/home/ryan/venvs/vllm`** | `uv venv --python 3.12` |
| Bootstrap window | uv install → wheels → model download, 07:06–07:14 | `ladder.md` "Bootstrap from nothing" |

### Model

| | |
|---|---|
| Repo | **`unsloth/Qwen3.8-27B-NVFP4`** |
| Revision | **`57926baca9a82b4d6906b43f2750d55315f5b10f`**, pinned with `--revision` on every launch |
| Size | **23.42 GB** of weights (23.44 GB total; 22 GB as `du` reports the snapshot) |
| Download | `hf download`, 07:08:00–07:12:05, ungated, **no HF token** |

NVFP4 was chosen over the FP8 fallback on a bandwidth argument
(`scoping.md` 1.5): `DESIGN-SUMMARY.md` line 218 gives GB10 memory bandwidth as
**273 GB/s**, and single-stream decode is bandwidth-bound at roughly
`bandwidth / weight bytes` — ~8.8 tok/s for the 30.9 GB FP8 build against
~11.7 tok/s for this 23.4 GB NVFP4 one. It loaded on the first non-environment
attempt, so `Qwen/Qwen3.8-27B-FP8` was never downloaded.

**Why it is loadable on this GPU, measured not inferred.** The step-1 log
(`logs/vllm-step1.log`) selects the CUTLASS FP4 tensor-core path on sm_121:

```
Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM
Using FLASHINFER attention backend out of potential backends: ['FLASHINFER', 'TRITON_ATTN']
FlashInfer resolved query dtypes: prefill=torch.bfloat16, decode=torch.bfloat16,
  decode_backend=xqa, kv_cache_dtype=torch.float8_e4m3fn, arch=sm121
```

`arch=sm121` is detected and used; there is no "no kernel image is available"
and **no "not supported" warning of any kind** in the log. The module FlashInfer
actually JIT-builds is `gen_gemm_sm120_module_cutlass_fp4` (visible in failure 3's
traceback), i.e. the **sm120 family target covers GB10** — the mechanism
`scoping.md` 2.3 predicted from the vLLM recipe's sm_120 result, now confirmed
on sm_121.

**The MTP `config.json` patch the workstation needs is NOT needed here.** Read
directly from the downloaded snapshot's `config.json`: `quantization_config.ignore`
has 303 entries and the only MTP-related one is **`"re:^mtp.*"`**, which excludes
the whole draft head from quantization; `model.safetensors.index.json` lists **15
`mtp.*` tensors** in `model_mtp.safetensors` (0.849 GB), none with a `weight_scale`
companion, i.e. genuinely unquantized. Config and weights agree, so the
workstation's mismatch failure (BF16 weights with an `ignore` list that omitted
them → "not found in params_dict" → 0 % acceptance) cannot occur. Step 4's log
contains no `not found in params_dict` and no missing/unexpected-key warning, and
acceptance is non-zero — the only proof that distinguishes a working drafter from
one that loaded and was ignored.

### Three bring-up failures before step 1 passed

All three are environment problems on the native path, not model or flag
problems. Each is a result.

**1. `Python.h: No such file or directory` (07:12:58)** —
`logs/vllm-step1-attempt1-FAILED-pythonh.log`:

```
ValidationError: Model architectures ['Qwen3_5ForConditionalGeneration'] failed to be inspected.
 ... /tmp/tmpd4rhjkax/cuda_utils.c:9:10: fatal error: Python.h: No such file or directory
 ... CalledProcessError: Command '['/usr/bin/gcc', '/tmp/.../cuda_utils.c', ... '-I/usr/include/python3.12']'
```

The venv had been built on the **system** interpreter `/usr/bin/python3.12`
(3.12.3) and `python3.12-dev` is not installed; Triton JIT-compiles a `cuda_utils`
shim at import time and needs the headers. Installing them needs `sudo apt`,
which is out of bounds. Fixed without touching system Python by
`uv python install 3.12` (uv-managed CPython 3.12.14 ships its own
`include/python3.12/Python.h`) and rebuilding the venv against it. **Anyone
reproducing this on a Spark needs a header-complete interpreter.**

**2. Default `--gpu-memory-utilization` is too high for unified memory (07:14:16)** —
`logs/vllm-step1-attempt2-FAILED-gpumemutil.log`:

```
ValueError: Free memory on device cuda:0 (111.55/121.63 GiB) on startup is less than
desired GPU memory utilization (0.92, 111.9 GiB). Decrease GPU memory utilization or
reduce GPU memory used by other processes.
```

vLLM 0.28.0's default is **0.92**, and on a UMA part "GPU memory" *is* host
memory: ~10 GiB of the 121.63 GiB is always already in use, so any fraction above
roughly 0.90 fails on arrival, before any model work.

**3. FlashInfer JIT cannot find `ninja` (07:19:21)** —
`logs/vllm-step1-attempt3-FAILED-ninja.log`:

```
FileNotFoundError: [Errno 2] No such file or directory: 'ninja'
 ... gen_gemm_sm120_module_cutlass_fp4().build_and_load()
 ... torch.ops.vllm.flashinfer_mm_fp4.default(..., 'cutlass')   [during profile_run]
```

FlashInfer builds the sm120-family CUTLASS NVFP4 GEMM the first time the profile
run touches an NVFP4 matmul and shells out to `ninja` and `nvcc` **by bare name**.
`ninja` is installed in the venv, but `serve.sh` was invoking `$VENV/bin/vllm`
without `$VENV/bin` on `PATH`. Fixed by exporting
`PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"`, which is now in both `serve.sh` and
the draft systemd unit.

### The flag ladder

Flags are cumulative: step N runs with the flags of steps 1..N. Serving identity
throughout: `--host 127.0.0.1 --port 8000 --served-model-name tier-a
--tensor-parallel-size 1 --revision <pinned> --max-model-len 65536 --max-num-seqs 8`.
Reproduce any step with `STEP=N bench/01/vllm/serve.sh`.

| Step | Flag added | Result | Time to ready | KV pool | Max concurrency @65,536 | `free -h` used after load |
|---|---|---|---|---|---|---|
| 1 | (plain) `--max-model-len 65536 --max-num-seqs 8` | **PASS** (4th attempt) | 354 s | 62.13 GiB / 1,772,202 tok | 27.04x | 96 GiB |
| 2 | `--enable-prefix-caching` | **PASS** | 196 s | 57.99 GiB / 1,653,418 tok | 25.23x | 94 GiB |
| 3 | `--scheduling-policy priority` | **PASS** | 196 s | 58.46 GiB / 1,667,072 tok | 25.44x | 94 GiB |
| 4 | `--speculative-config '{"method":"mtp","num_speculative_tokens":3}'` | **PASS** | 332 s | 56.80 GiB / 1,280,292 tok | 19.54x | 94 GiB |
| 5 | `--kv-cache-dtype fp8` | **PASS** (a measurable no-op) | 221 s | 56.95 GiB / 1,283,803 tok | 19.59x | — (not recorded) |
| 6 | `--enable-auto-tool-choice --tool-call-parser qwen3_coder` | **PASS** | — | — | — | — |
| 7 | `--limit-mm-per-prompt '{"image":4}'` | **PASS** | — | — | — | — |

Step 1 started 07:27:31 and logged `Application startup complete` at 07:33:25.
Its 354 s includes the one-off FlashInfer sm120 NVFP4 GEMM JIT build; once that is
in `~/.cache/flashinfer` the same configuration is ~196 s. Step 4 is longer again
because the MTP draft head is a second `torch.compile` target
(`.../torch_compile_cache/40378b1dfc/rank_0_0/eagle_head`).
`nvidia-smi --query-gpu=memory.used,memory.total` returns `[N/A], [N/A]` on GB10
at every step, so `free -h` is the memory column.

**Three flags beyond the brief's list**, each justified:

1. **`--gpu-memory-utilization 0.70`** (= 85.14 GiB). The brief says leave it at
   the default; the default *fails on this box* (failure 2 above, recorded first
   as the brief requires). 0.70 leaves ~36 GiB for the host and still yields a KV
   pool ~2.4–3.4x the `8 x 65536` = 524,288 tokens the brief's `--max-num-seqs 8`
   at full context needs (`ladder.md`, failure 2: "a KV pool 3x larger than
   `8 x 65536` needs"). The 19.5–27.0x column in the table above is vLLM's own
   "maximum concurrency for 65,536 tokens **per request**", not a multiple of
   `8 x 65536`.
2. **`--reasoning-parser qwen3`**, from the model's own vLLM recipe
   (`scoping.md` 1.6): the Qwen3.8 chat template opens every assistant turn with
   `<think>`, so without it the entire reasoning block lands in `message.content`.
   Carried from step 1 onward.
3. **`--enable-prompt-tokens-details`**, frontend-only, default `False` in 0.28.0.
   Without it `usage.prompt_tokens_details` comes back `null` and step 2's
   `cached_tokens` — which the brief asks for by name — is unobtainable. The first
   step-2 run (`logs/vllm-step2-run1.log`) is the evidence: identical metrics,
   `"prompt_tokens_details": null`.

`VLLM_USE_DEEP_GEMM` was **not set**, per the brief, and nothing failed without it.

### Step findings

**DeepGEMM: the inherited hypothesis is rejected on this box — and so is the
recipe's claim.** `scoping.md` 1.6 quotes the vLLM recipe saying vLLM
auto-disables DeepGEMM for `model_type=qwen3_5_text` on Blackwell. That is *not*
what happens here. Step 1's log:

```
deep_gemm not found in site-packages, trying vendored vllm.third_party.deep_gemm
DeepGEMM PDL enabled on vllm.third_party.deep_gemm.
DeepGEMM E8M0 enabled on current platform.
```

DeepGEMM was **enabled** from the vendored copy, not auto-disabled, and the server
loaded and served correctly anyway with `VLLM_USE_DEEP_GEMM` unset. The RRRobot
workstation's `VLLM_USE_DEEP_GEMM=0` ("DeepGemm asserts 'Unknown SF transformation'
on sm_120") therefore **does not need to be carried to GB10 / vLLM 0.28.0**. Per
`CLAUDE.md` this hypothesis is now closed: unset, on this box, works.

**Step 2 — prefix caching verified two ways.** Two identical ~16k chat prompts
(`probe.py prefix`, deterministic `alphaNNNN` filler sized by the server's own
`/tokenize`):

```
built prompt: 16017 tokens (tokenizer count)
request 1: wall 9.16s prompt_tokens=16048 cached_tokens=0
   prompt_tokens_details: {"cached_tokens": 0,     "created_cache_tokens": 15680}
request 2: wall 1.74s prompt_tokens=16048 cached_tokens=15680
   prompt_tokens_details: {"cached_tokens": 15680, "created_cache_tokens": 0}

/metrics delta across the two requests:
  vllm:prefix_cache_queries_total  +32096
  vllm:prefix_cache_hits_total     +15680   (48.9% of queries; 97.7% of the second prompt)
```

Both required numbers agree at **15,680**; wall time **9.16 s → 1.74 s**.

**The attention block size is 1,600 tokens, which changes what can cache.** The
model is 48 gated-DeltaNet (linear) layers + 16 full-attention layers, so vLLM
enlarges the attention page to match the mamba page:

```
step 2:  Setting attention block size to 1568 tokens to ensure that attention page size is >= mamba page size.
step 4:  Setting attention block size to 1600 tokens ...
         Mamba cache mode is set to 'align' for Qwen3_5ForConditionalGeneration by default when prefix caching is enabled
```

Prefix caching therefore works at ~1,600-token granularity, not the usual 16.
Measured on the step-4 configuration, two identical prompts per size:

| Prompt tokens | complete 1,600-blocks | created (run 1) | **cached (run 2)** |
|---|---|---|---|
| 2,054 | 1 | 1,600 | **0** |
| 3,553 | 2 | 1,600 | **1,600** |
| 5,052 | 3 | 3,200 | **3,200** |
| 8,049 | 5 | 6,400 | **6,400** |
| 16,048 | 10 | 14,400 | **14,400** |

With MTP on, the rule is `cached = (floor(prompt/1600) - 1) * 1600` — the last
complete block is never reused because the drafter needs it live. Without MTP
(step 2) the 16,048-token prompt cached the full `10 x 1568 = 15,680`.
**Consequence for Part E:** the interactive turn's 16k stable prefix caches ~90 %
of its prompt, the ambient appraiser's 4k prefix caches only 1,600 of ~4,000
tokens, and the 500-token scene gist and 300-token floor classifier cache
**nothing at all**. Prefix caching on this architecture is a large-prompt feature.

**Step 3** loads and serves; `non-default args` in the log confirms
`'scheduling_policy': 'priority'`, and an 8-token completion returned in 0.933 s.
Whether priority is *honoured* is Part E's measurement, not this step's.

**Step 4 — MTP acceptance.** 10 requests x 150 tokens (`probe.py mtp`), `/metrics`
deltas: 604 drafts, 1,812 draft tokens (= 604 x 3), 895 accepted; per-position
437 / 294 / 164.

- **Overall acceptance 895 / 1,812 = 0.4939.**
- **Per position: pos0 0.724, pos1 0.487, pos2 0.272.**
- Mean accepted per draft 895/604 = 1.48, i.e. **2.48 tokens emitted per
  target-model forward pass** — the real speedup multiplier.

The recipe's headline 0.788 for this checkpoint is close to this box's
**position-0** rate (0.724), not to the all-positions rate; vLLM's own warning
that `num_speculative_tokens > 1` reuses the single MTP layer and lowers
acceptance is visible in the falling curve. `DESIGN-SUMMARY.md` 6.3's 28–38 tok/s
should be read as "with MTP", and against a 2.48x multiplier rather than the
2.3–2.8x that 0.788 implies.

**Step 5 — `--kv-cache-dtype fp8` is a no-op on this checkpoint**, because the KV
cache was already FP8 at step 1: the checkpoint's
`quantization_config.kv_cache_scheme` is `8-bit float, per-tensor, static` and
vLLM honours it with `--kv-cache-dtype auto` (step 1's log already said
`kv_cache_dtype=torch.float8_e4m3fn`). KV pool step 4 → step 5:
**1,280,292 → 1,283,803 tokens (+0.27 %, noise)**. Same 5 requests on both, after
an identical 10-request warmup:

| Request | step 4 TTFT | step 5 TTFT | step 4 decode | step 5 decode |
|---|---|---|---|---|
| 16k prompt | 8.258 s | 8.172 s | 16.03 tok/s | 16.17 tok/s |
| 2k #0 | 1.015 s | 0.995 s | 16.84 tok/s | 17.00 tok/s |
| 2k #1 | 1.120 s | 1.111 s | 17.70 tok/s | 17.77 tok/s |
| 2k #2 | 1.008 s | 0.999 s | 18.28 tok/s | 18.32 tok/s |
| 2k #3 | 1.006 s | 1.008 s | 19.84 tok/s | 19.86 tok/s |

Every pair within 1 %. MTP acceptance also unchanged (0.4947 vs 0.4939). The flag
is kept only because it makes the intent explicit and costs nothing. Note the
decode figures come from `usage.completion_tokens`, not SSE chunk counts — with
MTP a chunk can carry several accepted tokens, so the chunk-derived ~7.5 tok/s
understates the real rate by the acceptance multiplier.

**Step 6 — tool calling parses.** One request with a `get_weather` definition
(`probe.py tools`), raw response trimmed:

```json
"message": {
  "role": "assistant",
  "content": null,
  "tool_calls": [
    {
      "id": "chatcmpl-tool-92f3efacbd406137",
      "type": "function",
      "function": {
        "name": "get_weather",
        "arguments": "{\"city\": \"Calgary\", \"unit\": \"celsius\"}"
      }
    }
  ]
},
"finish_reason": "tool_calls",
"system_fingerprint": "vllm-0.28.0-67e5e4df",
"usage": {"prompt_tokens": 311, "completion_tokens": 40, "total_tokens": 351}
```

Right function name, both parameters including the requested `celsius`, `content`
null, `finish_reason` `tool_calls`. **Why `qwen3_coder`:** the checkpoint's card
names no parser, so the evidence is `chat_template.jinja` in the snapshot, which
instructs the model to emit `<tool_call><function=name><parameter=p>value` — the
Qwen **XML** dialect, not Hermes' JSON-in-`<tool_call>`, so `hermes` would leave
the call unparsed (which is exactly what the workstation measured empirically on
2026-07-07). In vLLM 0.28.0 `qwen3_coder` and `qwen3_xml` are aliases for the same
`Qwen3EngineToolParser` class; `qwen3_coder` was used because it matches both the
model's vLLM recipe and the name already in production on the workstation.

**Step 7 — vision, with `--limit-mm-per-prompt '{"image":4}'`.** The legacy
count-only form was verified against this build with
`vllm serve --help=limit-mm-per-prompt` before use. Test images are generated
in-process by `probe.py` with stdlib `zlib` + `struct` only (a hand-rolled PNG
encoder), 224x224, so the test is byte-for-byte reproducible with no image
library.

One image (ground truth: red square on white) — response verbatim:

```
A red square.
```

`usage.prompt_tokens_details.multimodal_tokens: {"image": 64}`.

Four images (red square; blue circle; green horizontal stripe; yellow triangle) —
response verbatim:

```
The first image features a solid red square.
The second image displays a solid blue circle.
The third image shows a horizontal green rectangle.
The fourth image contains a solid yellow triangle.
```

`multimodal_tokens: {"image": 256}` — 64 per image, so all four were really
ingested. **4/4 correct**, in order, right colours and shapes; both requests
returned HTTP 200.

### Final configuration

Every step passed, so the final configuration is step 7 with all flags cumulative:

```
/home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 \
  --host 127.0.0.1 \
  --port 8000 \
  --served-model-name tier-a \
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f \
  --tensor-parallel-size 1 \
  --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.70 \
  --reasoning-parser qwen3 \
  --max-model-len 65536 \
  --max-num-seqs 8 \
  --enable-prefix-caching \
  --scheduling-policy priority \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3}' \
  --kv-cache-dtype fp8 \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  --limit-mm-per-prompt '{"image":4}'
```

with `PATH="$VENV/bin:/usr/local/cuda/bin:$PATH"` and `HF_HUB_OFFLINE=1`, and
`VLLM_USE_DEEP_GEMM` deliberately unset.

Launch script: **`bench/01/vllm/serve.sh`** (`STEP` defaults to 7; `DETACH=1` for
background, `DRY_RUN=1` to print the command).
Draft systemd unit: **`deploy/tier-a-vllm.service`** — a user unit, written from
the command above, **never started** and marked so in its own header comments
(no sudo on this box, and starting it would have taken port 8000 from the server
Part E needs).

**Memory.** `nvidia-smi` reports `[N/A]` for both `memory.used` and `memory.total`
on GB10 throughout — it is a unified-memory part, so **`free -h` is the only real
memory number on this box**. vLLM's own accounting at load:

```
Available KV cache memory: 57.47 GiB
GPU KV cache size: 1,295,506 tokens, Maximum concurrency for 65,536 tokens per request: 19.77x
Free memory on device (111.92/121.63 GiB) on startup. Desired GPU memory utilization is
(0.7, 85.14 GiB). Actual usage is 25.33 GiB for consumed memory (weights + non-torch),
2.34 GiB for peak activation, and 0.17 GiB for CUDAGraph memory.
init engine (profile, create kv cache, warmup model) took 22.27 s (compilation: 9.67 s)
```

| `free -h` | total | used | free | shared | buff/cache | available |
|---|---|---|---|---|---|---|
| after load | 121Gi | **94Gi** | 3.6Gi | 610Mi | 25Gi | **26Gi** |
| after one 64k-context request | 121Gi | **95Gi** | 3.0Gi | 630Mi | 25Gi | **26Gi** |

(swap 15Gi total, 1.6Gi used in both, first touched during the very first model
load and not growing since.)

**Unchanged within noise** — the KV pool is reserved up front, so a full-context
request costs no extra host memory. That 64k request was a **63,042-token prompt**
and was **accepted, not rejected**: it returned `content: 'ACK'` with
`usage.prompt_tokens: 63042` and `created_cache_tokens: 62400`, in **45.41 s**
(≈1,388 tok/s prefill). The `--max-model-len 65536` ceiling was not reached and no
error was raised.

Steady state with the server up is ~94–96 GiB used of 121 GiB, ~26 GiB available.
**There is no headroom for a second large model**, which matters when Tier B and
the STT/TTS stacks arrive. `--gpu-memory-utilization` is the obvious lever: vLLM
reports `--kv-cache-memory=61363888845` (57.15 GiB) would fit the same pool
exactly, and the current pool is **2.5x** the `8 x 65536` = 524,288 tokens the
brief asks for, so 0.45–0.50 would still leave ample KV and free ~25 GiB. Not
changed here because the brief fixes the ladder. (`ladder.md`'s steady-state note
calls that same pool "19.77x the `8 x 65536`"; it is not — 1,295,506 / 524,288 =
2.47. 19.77x is vLLM's own printed "maximum concurrency for 65,536 tokens **per
request**". `ladder.md` states it correctly in failure 2 and incorrectly here, so
the arithmetic above is quoted rather than either sentence.)

One operational note for Part E: two Triton kernels JIT-compile on the **first
inference request**, not during warmup (`precopy_mamba_align_fused_kernel`,
`postprocess_mamba_fused_kernel`, plus `eagle_prepare_*` for MTP), each logged as
`Triton kernel JIT compilation during inference ... causes a latency spike`. The
first request after a restart took 21.3 s for 8 tokens; the second took 0.93 s.
The server handed to Part E at the end of Part D (PID 162738, launched 08:13:29,
ready 08:17:14, `bench/01/logs/vllm-final.log`, KV pool 57.62 GiB /
1,299,017 tokens, warm 8-token completion 0.798 s) was warm when Part E's first
two runs used it; **it is not the process running now** — Part E restarted the
server twice and the one left up is PID 273403 (see § Part E, "Run times").

Idle draw with the server up and nothing in flight: **12.60 W / 51 °C** at
step 1 and **12.59 W / 50 °C / SM 2411 MHz** on this server (`ladder.md`,
step 1 and "The server left running for Part E"). That is the 12.6 W baseline
Part E's power comparison uses, against 10.16 W with no engine at all (Part B).

### Versus expectations

`DESIGN-SUMMARY.md` 6.3 expects prefill ~4,000 tok/s, decode 28–38 tok/s and warm
TTFT ~0.5 s. **This box comes in low on all three.** Decode measured
**16–20 tok/s** with MTP on (steps 4 and 5, five requests each, from
`usage.completion_tokens`) — roughly half the low end of the expectation. Prefill
measured **1,965 tok/s at a 16k prompt** (16,048 tokens in 8.172 s) and
**1,388 tok/s at 63k** (63,042 tokens in 45.41 s), against ~4,000 expected — and
it *falls* with context length rather than holding. Cold 2k TTFT is **~1.0 s**
against the 0.5 s warm expectation; the warm/cached case is Part E's to measure,
and step 2 already shows a cached 16k prompt going 9.16 s → 1.74 s, so the warm
number will be much better than the cold one. The frame for the shortfall is the
bandwidth argument `scoping.md` 1.5 takes from `DESIGN-SUMMARY.md` line 218: GB10
has **273 GB/s** of memory bandwidth, which puts a bandwidth-bound single-stream
ceiling of ~11.7 tok/s on a 23.4 GB checkpoint *before* speculation. The measured
16–20 tok/s is 1.4–1.7x that ceiling — MTP is delivering real speedup, but less
than 2.48 tokens per forward would imply. Even at the full 2.48x the ceiling is
only ~29 tok/s, the very bottom of the 28–38 expectation, so on this box that
expectation was reachable only with an acceptance rate near the recipe's 0.788;
this box measured **0.4939**.

Where the 28–38 tok/s expectation itself comes from, and how like-for-like it is,
is a desk study in `bench/01/vllm/tuned-recipes.md` — summarised in § Part E,
"Versus `DESIGN-SUMMARY.md` expectations".

### Blocked / untested in Part D

- **The NGC container cross-check** (`nvcr.io/nvidia/vllm:26.08-py3`, vLLM 0.27.1)
  and the upstream arm64 image: blocked on Docker socket permission, pending Ryan
  running `sudo usermod -aG docker ryan`. `RUNTIME=docker` in `serve.sh` is
  documentation only and has never been executed on this box.
- **`deploy/tier-a-vllm.service`** is a draft and has never been started.
- **Only the `unsloth` NVFP4 checkpoint was tried.** It loaded on the first
  non-environment attempt, so the `Qwen/Qwen3.8-27B-FP8` fallback named in the
  brief was never downloaded.

## Part E: robot-shaped benchmark

Full per-run tables, the aliasing caveat and the raw numbers:
`bench/01/runs/COMPARISON.md`. Raw output per run under
`bench/01/runs/<name>/` (`requests.jsonl`, `metrics.prom.gz`, `summary.json`,
`summary.txt`, `gpu.csv`, `snapshot-min30.txt`).

### Method

| | |
|---|---|
| Load generator | `bench/01/loadgen.py` — four asyncio streams on fixed schedules: interactive 30 s (16k stable prefix + 1.5k volatile tail, priority 0, 150 tok streamed), ambient 10 s (4k prefix + 1k brief, priority 1, 60 tok), scene 20 s (640×480 PNG + ~500 tok, priority 1, 80 tok), floor 30 s at +2 s offset (~300 tok, priority 1, 24 tok, hard 1.0 s client deadline). 60 s warm-up excluded from every statistic. |
| GPU sampling | `bench/01/gpu_sample.sh <duration> <outdir>/gpu.csv`, started just before each run, same duration, one row per 10 s. Plus one 1 Hz `nvidia-smi --loop-ms=1000` burst mid-`final-60m` (`runs/final-60m/gpu-1hz-burst.csv`) — see "the 10 s sampler aliases" below. |
| Restart hygiene | `bench/01/warmup.py` after every server restart: one 16k interactive-shaped request, one small text request, one image request, so the 21 s first-request Triton/FlashInfer JIT spike recorded in Part D never landed inside a timed run. |
| Aggregation | `bench/01/compare_runs.py` (reads `summary.json` + `gpu.csv`, emits the tables). |
| Server, runs 1/2/4 | The **final Part D configuration**, `STEP=7 bench/01/vllm/serve.sh`: `--gpu-memory-utilization 0.70 --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority --speculative-config '{"method":"mtp","num_speculative_tokens":3}' --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt '{"image":4}' --enable-prompt-tokens-details`, model `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f` served as `tier-a`, vLLM 0.28.0, driver 580.173.02 / CUDA 13.0. |
| Server, run 3 | **Exactly that command with `--scheduling-policy priority` removed**, nothing else changed. Command recorded verbatim on the `COMMAND:` line of `bench/01/logs/vllm-prio-off.log`; the server's own `non-default args:` line in that log has no `'scheduling_policy'` key, while runs 1/2/4 have `'scheduling_policy': 'priority'`. |

### Thinking setting: OFF on all four streams, in all four runs

`chat_template_kwargs {"enable_thinking": false}` was sent on **every stream
including the interactive turn**, identically in all four runs
(`summary.json → config.enable_thinking_false_streams =
["interactive","ambient","scene","floor"]`).

This was changed to match production before run 1. The production interactive
turn goes through `CortexResident`, whose provider is built with
`disable_thinking=True` (`RRRobot brain/reachyd/providers/cortex.py:30`) and
re-set every turn from the live `cortex_thinking` knob, which **defaults to
False** (`cortex_resident.py:188-196` and `:252`); the kwarg is attached to the
streaming body at `_openai_compat.py:350-351`. The floor classifier
(`brain/reachyd/turn/engine.py:675`) and the warm cache
(`context/warm_cache.py:233`) send it too. `loadgen.py` previously sent it on
ambient/scene/floor only; it now sends it on all four by default, with a new
`--interactive-thinking` flag for the `cortex_thinking=true` case.

**This is what TTFT means here: time to the first *answer* token.** With
thinking on, TTFT-to-first-content would also contain the entire reasoning
phase, and none of the numbers below would be comparable to a spoken-turn
budget.

### Run times

| run | started → ended (ISO, box clock = UTC) | server | client |
|---|---|---|---|
| `prio-send-30m` | 2026-09-04T08:21:13 → 08:51:13 | priority ON, PID 162738 (the warm Part D server, no restart) | `--priority-mode send --duration 1800` |
| `prio-omit-30m` | 2026-09-04T08:54:24 → 09:24:24 | same server, no restart | `--priority-mode omit --duration 1800` |
| `prio-off-30m` | 2026-09-04T09:32:03 → 10:02:03 | priority OFF, restarted, PID **224821**, warmed | `--priority-mode omit --duration 1800` |
| `final-60m` | 2026-09-04T10:09:22 → 11:09:22 | priority ON, restarted, PID 273403, warmed | `--priority-mode send --duration 3600` |

Run 3's PID is taken from its own server log, which prints `(APIServer
pid=224821)` on every line (`bench/01/logs/vllm-prio-off.log`) — the same field
that gives 162738 and 273403 for the other two servers.
`bench/01/runs/COMPARISON.md` records 224819 for this run; the log is the
primary record and 224819 is most likely the launcher's PID, two below it.

### The three priority runs, side by side

| metric | 1. `prio-send-30m`<br>priority ON, sent | 2. `prio-omit-30m`<br>priority ON, omitted | 3. `prio-off-30m`<br>priority OFF |
|---|---|---|---|
| interactive TTFT p50 | **3.236 s** | **3.267 s** | **2.759 s** |
| interactive TTFT p95 | 4.364 s | 4.496 s | 4.122 s |
| interactive TTFT warm p50 / p95 | 3.236 / 4.364 s | 3.267 / 4.496 s | 2.759 / 4.122 s |
| interactive decode p50 | 13.58 tok/s | 13.98 tok/s | 13.20 tok/s |
| interactive turn total p50 | 5.997 s | 6.107 s | 6.248 s |
| ambient TTFT p50 | 1.836 s | 1.835 s | 1.808 s |
| scene TTFT p50 | 2.101 s | 2.094 s | 2.070 s |
| floor timeouts | 58 / 58 = **100.0 %** | 58 / 58 = **100.0 %** | 58 / 58 = **100.0 %** |
| requests (total / scored) | 390 / 377 | 390 / 377 | 390 / 377 |
| errors (non-timeout) | 0 | 0 | 0 |
| interactive prompt / cached tokens p50 | 15,324 / 11,200 | 15,324 / 11,200 | 15,324 / 11,200 |
| prefix cache hit rate (metrics delta) | 0.5103 | 0.5100 | 0.5090 |
| MTP acceptance rate | 0.7529 | 0.7427 | 0.7354 |
| preemptions | 0 | 0 | 0 |
| GPU power mean / max, 10 s sampler *(aliased low, see below)* | 14.5 / 25.7 W | 15.4 / 57.8 W | 14.4 / 23.4 W |
| GPU temp max, 10 s sampler | 61 °C | 65 °C | 60 °C |
| SM clock min / mean, 10 s sampler | 2366 / 2405 MHz | 2366 / 2404 MHz | 2405 / 2405 MHz |
| throttle reasons seen, 10 s sampler (180 samples each) | `0x0` only | `0x0` only | `0x0` only |
| `MemAvailable` min | 25.3 GiB | 25.1 GiB | 26.1 GiB |

The three runs are the same run. The only differences that exceed run-to-run
noise are in run 3, which was also the only one of the three on a freshly
restarted server, so its 0.48 s advantage cannot be attributed to the flag.

**Why they are the same: there was no queue.** Across the 361 engine log samples
of `final-60m`, `Waiting:` was **0 in every one** and `Running:` peaked at **3**
of the 8 sequence slots, with KV cache usage peaking at 4.6 % of the 1.3 M-token
pool. A priority policy can only reorder a backlog, and this load never built
one. The latency here is model forward time and batch-step granularity.

### Conclusion (the one sentence the brief asks for)

**No — sending `priority` does not reduce interactive TTFT under ambient load on
this box: with priority scheduling on, sending the field moved interactive TTFT
p50 from 3.267 s to 3.236 s, a 0.031 s (0.9 %) change well inside run-to-run
noise, while turning priority scheduling off entirely gave the fastest p50 of
the three at 2.759 s.**

### The 60-minute final-configuration run

| metric | `final-60m` |
|---|---|
| duration | 3,600 s, 2026-09-04T10:09:22 → 11:09:22 |
| interactive TTFT p50 / p95 | **3.233 s / 4.341 s** |
| interactive TTFT warm p50 / p95 | 3.233 s / 4.341 s |
| interactive decode p50 | **13.57 tok/s** |
| interactive turn total p50 | 6.312 s |
| ambient TTFT p50 | 1.828 s |
| scene TTFT p50 | 2.086 s |
| floor timeouts | **118 / 118 = 100.0 %** |
| requests | 780 total, 767 scored (118 interactive, 354 ambient, 177 scene, 118 floor) |
| errors (non-timeout) | **0** |
| restarts / OOM | **none / none** |
| interactive prompt / cached tokens p50 | 15,326 / 11,200 (73.1 % of the prompt served from cache) |
| prefix cache hit rate (metrics delta) | 0.5114 (1,920,000 hits / 3,754,086 queries) |
| MTP acceptance rate | 0.7408 (23,725 accepted / 32,025 drafted); mean acceptance length 3.25 from the engine log |
| preemptions | 0 |
| GPU power, 10 s sampler (360 samples, whole run) | mean 14.2 W, max 22.5 W — **aliased low, see below** |
| GPU power, 1 Hz burst (125 samples, 10:51:08–10:53:12) | **mean 30.8 W, p50 25.3 W, p90 68.0 W, max 69.3 W** |
| GPU util, 10 s sampler | mean 4.5 %, p90 5 % — **aliased low** |
| GPU util, 1 Hz burst | mean 47.4 %, p90 96 % (the reading is effectively binary: 2–5 % idle, 96 % busy) |
| GPU temp max, 10 s sampler | 59 °C — **also aliased low** |
| GPU temp max, 1 Hz burst | **66 °C** |
| SM clock min / mean, 10 s sampler | 2405 / 2405 MHz |
| SM clock min, 1 Hz burst | **2366 MHz** (3 samples at 2366, 28 at 2372, 91 of 125 at 2405) |
| throttle reasons seen, 10 s sampler | `0x0` in all 360 samples: **nothing throttled** (the burst does not record this column) |
| memory at minute 30, `free -h` | 121 Gi total, **95 Gi used, 26 Gi available**, 2.6 Gi free, 25 Gi buff/cache, swap 1.6 Gi of 15 Gi (unchanged from before the run) |
| memory at minute 30, `nvidia-smi` | **N/A on GB10** — `memory.used` and `memory.total` both report `[N/A]` because memory is unified; `free -h` is the only real memory number on this box |

Server-log watch over the 1,646 lines written during the run
(`runs/final-60m/server-log-watch.txt`):
`grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt'`
→ **no matches**.

### Wall watts (Ryan's external meter — physical step, not done by this session)

The box cannot report input power (Part A: no `/sys/class/power_supply` nodes,
all `nvidia-smi` power limits `N/A`), so these must come from the meter.

| Time into `final-60m` | Wall watts |
|---|---|
| minute 10 (≈2026-09-04T10:19Z) | ______ W |
| minute 30 (≈2026-09-04T10:39Z) | ______ W |

### The 10 s GPU sampler aliases against the ambient stream

`gpu_sample.sh` samples every 10 s and the ambient stream fires every 10.0 s, so
the sampler keeps landing in the same phase of the load cycle — in the gaps. Over
`final-60m` it reports mean power 14.2 W and mean utilisation 4.5 %, barely above
the 12.6 W Part D measured with the server up and idle. A 1 Hz burst during the
same run (125 samples) reports mean 30.8 W, p90 68.0 W, max 69.3 W and mean
utilisation 47.4 %. **Quote the 1 Hz numbers; read every `gpu.csv` power and
utilisation column in this task as aliased low.**

**Temperature and SM clock are aliased too — correcting `COMPARISON.md` and
`bench/01/README.md`.** Both say the temperature, clock and throttle columns
"move slowly and are unaffected"; the burst CSV from the same run disagrees with
the `gpu.csv` from that run on two of the three. Recomputed here from the raw
files:

| column, `final-60m` | 10 s sampler (`gpu.csv`, 360 samples) | 1 Hz burst (`gpu-1hz-burst.csv`, 125 samples) |
|---|---|---|
| temp max | 59 °C | **66 °C** |
| SM clock min | 2405 MHz | **2366 MHz** (34 of 125 samples below 2405) |
| throttle bitmask | `0x0` in all 360 | not recorded by the burst |

`COMPARISON.md` also says the 2366 MHz floor was "seen twice" across the four
runs; `gpu.csv` has it four times (once in `prio-send-30m`, three times in
`prio-omit-30m`), plus single samples at 2372 and 2392. Only the throttle
bitmask is genuinely unaffected. This is a defect in `gpu_sample.sh`'s cadence,
not in the data it recorded — but it costs the temperature and clock columns
their maxima and minima as well as power and utilisation.

### The floor classifier misses its 1 s deadline 100 % of the time — and why

All 292 floor requests across the four runs missed the 1.0 s deadline, and not
one produced even a first content token inside it (`ttft_s` is `null` in every
floor record). That is not the model being too slow for the task. On an **idle**
server the same request shape with no deadline (`bench/01/floor_probe.py`,
output `runs/final-60m/floor-probe-idle.txt`, run immediately after the 60-minute
run) completes comfortably:

```
floor TTFT   mean 0.402 s  median 0.417 s  min 0.289 s  max 0.426 s
floor total  mean 0.537 s  median 0.550 s   (3-4 completion tokens)
```

So the floor turn has ~0.46 s of headroom on a quiet box and loses all of it to
the ambient, scene and interactive traffic sharing the same engine. Priority
cannot recover it: the floor stream is priority 1 (low) both in the loadgen and
in the production brain (`RRRobot brain/reachyd/turn/engine.py:675` sends
`"priority": 1` on the floor classify call), and in any case there was no queue
for the policy to act on. Options for task 02+ are product decisions, not server
flags: raise the floor turn's priority above the other background work, move it
to a small dedicated model, widen the deadline, or drop the ambient cadence.

### Versus `DESIGN-SUMMARY.md` expectations

`DESIGN-SUMMARY.md` 6.3 expects, for Qwen3.8-27B on one GB10: prefill ~4,000
tok/s, decode 28–38 tok/s, warm TTFT ~0.5 s turn-level, and 60–90 W under
inference (against 22 W idle). **This box is low on the first three and, on the
GPU rail alone, at the bottom of the fourth.**

| expectation | measured here | gap |
|---|---|---|
| prefill ~4,000 tok/s | the interactive turn's own fresh prefill is 4,126 uncached tokens in a 3.233 s TTFT = **1,277 tok/s end-to-end**; Part D measured 1,965 tok/s at a cold 16k prompt. The engine's own 10 s windows during `final-60m` peak at **838 tok/s** (mean 504) but include idle time, so they are a floor, not a prefill rate. The 1,641 tok/s window that an earlier draft quoted is at 10:09:18, four seconds **before** the run started — it is `warmup.py`'s 16k request, not `final-60m`. | **2.0–3.1× low** |
| decode 28–38 tok/s | interactive (15k context) **13.57 tok/s** p50; ambient (4.8k) 23.80; scene (1k) 24.80 | **2.1–2.8× low on the turn that matters**; even the short-context streams sit below the 28 floor |
| warm TTFT ~0.5 s | interactive warm p50 **3.233 s**, with 73.1 % of the 15.3k prompt served from prefix cache | **6.5× high.** The 0.5 s figure is reachable on this box only for a short prompt: the 445-token floor turn hits 0.402 s TTFT on an idle server. It is the 16k robot prompt, not the model, that costs the other 2.8 s |
| 60–90 W under inference (whole box) | GPU rail only: **68.0 W p90, 69.3 W max, 30.8 W mean** at 1 Hz, against 12.6 W idle on the same counter. Whole-box wall power is unmeasured — see the blanks above | GPU-rail peak sits at the bottom of the band; the box figure will be higher and is pending Ryan's meter |
| — | temperature max **66 °C** (1 Hz burst; the 10 s sampler saw only 59 °C), SM clock down to **2366 MHz** in the burst — 1.6 % off boost, and 2405 MHz in 91 of its 125 samples — and throttle bitmask `0x0` in all 900 10 s samples across the four runs | **no thermal or power throttling at any point**; the clock dips are brief and are not accompanied by a throttle reason |

Two things did come in *better* than Part D: the MTP acceptance rate is **0.7408**
on this traffic, against 0.4939 on Part D's synthetic probe, and prefix caching
delivers 11,200 of the interactive turn's 15,326 prompt tokens from cache. Both
help; neither closes the gaps above.

**How much of the decode gap is the expectation rather than the box.**
`bench/01/vllm/tuned-recipes.md` traces `DESIGN-SUMMARY.md` 6.3's 28–38 tok/s to
one published recipe — SGLang + NVFP4 + DSpark/DFlash2, NVIDIA forum thread
380257 — and establishes that its headline was measured at concurrency 1 on code
and math prompts, with its own author confirming that free prose on the same
setup runs at 12–17 tok/s. That thread also contains a run of **vLLM + our exact
`unsloth` NVFP4 checkpoint + MTP** on a GB10, averaging **~21.4 tok/s** across
its battery, 16.0 on English prose and 22.8 on English code; our 16–20 tok/s sits
inside that range, and our 16k robot prompt is prose-shaped or worse. The
veloGB10 "75 tok/s" number Ryan first pointed at is not like-for-like — it is a
different from-scratch engine on a different checkpoint, its 4x/2x/1x headline
figures are machine counts rather than concurrency, and no independent
single-Spark report in that thread reproduced 75. The same file lists what is
transferable without Docker or
sudo: DFlash2 is already in the installed vLLM 0.28.0 wheel, an A/B of
`num_speculative_tokens`, and controlling box load and warm state before
measuring. Those are follow-ups for the next brief; nothing in that file was run
on gx10-1, and every claim in it is a citation of someone else's measurement.

## Acceptance

Checked against the four bullets in
`docs/tasks/01-gx10-baseline-and-tier-a.md` § Acceptance.

| # | Acceptance bullet | Status |
|---|---|---|
| 1 | Parts A, B and D are recorded in files. Part C is recorded, or recorded as "not run, adapter not available". | **PASS** |
| 2 | The final Tier A configuration survives the 60-minute run with no restarts, no OOM and no floor-classifier timeout rate above 5 percent. | **FAIL** (on the third clause only) |
| 3 | The three priority runs are in the results file side by side, with the conclusion stated in one sentence. | **PASS** |
| 4 | `deploy/` has a draft unit for Tier A. `bench/01/` has every script needed to reproduce the numbers. | **PASS** |

**1 — PASS.** Part A: § Part A above, raw in `bench/01/sysinfo.txt` and
`bench/01/sysinfo-net.txt`, collected by `bench/01/collect_sysinfo.sh`. Part B:
§ Part B above, raw in `bench/01/idle/idle.csv` + `nodes.txt` + `pre.txt`,
scripts `bench/01/idle/sample.sh` and `summarize.py`. Part D: § Part D above,
full record in `bench/01/vllm/ladder.md`, per-step logs in `bench/01/logs/`,
launcher `bench/01/vllm/serve.sh`. Part C: recorded above as **not run, Ryan not
present** — it is a physical adapter swap, which `CLAUDE.md` assigns to Ryan.

**2 — FAIL, and only on the floor-timeout clause.**

- No restarts: **pass.** One server process (PID 273403) served the whole
  60 minutes; `ps` shows it started 10:05:09 and the run ended 11:09:22.
- No OOM: **pass.** `grep -inE 'error|traceback|out of memory|oom|cuda
  error|abort|exception|restart|preempt'` over the 1,646 log lines the server
  wrote during the run returns **no matches**
  (`bench/01/runs/final-60m/server-log-watch.txt`); `free -h` at minute 30 shows
  95 Gi used / 26 Gi available, unchanged from before the run, and swap flat at
  the 1.6 Gi first touched during Part D's initial model load; vLLM reported
  **0 preemptions** and a peak KV cache usage of 4.6 %.
- Floor-classifier timeout rate ≤ 5 %: **fail.** The rate was **100 %** —
  118 of 118 floor requests missed the 1.0 s deadline in `final-60m`, and 58 of
  58 in each of the three 30-minute runs (292 of 292 overall). Cause is measured,
  not guessed: on an idle server the identical request shape returns in 0.537 s
  with a 0.402 s TTFT (`bench/01/floor_probe.py`,
  `bench/01/runs/final-60m/floor-probe-idle.txt`), so the ~0.46 s of headroom is
  entirely consumed by contention with the ambient/scene/interactive streams. It
  is not fixable with a server flag — see § Part E, "The floor classifier misses
  its 1 s deadline 100 % of the time — and why".

The other two clauses of bullet 2 pass, and the 60-minute run is otherwise clean:
780 requests, **0 non-timeout errors**, no throttling (`0x0` in all 360 10 s
samples), SM clock never more than 1.6 % off boost (2366 MHz minimum in the 1 Hz
burst; the 10 s sampler saw 2405 MHz throughout).

**3 — PASS.** § Part E, "The three priority runs, side by side" (one table, three
columns), with the required single sentence under "Conclusion": sending
`priority` does **not** reduce interactive TTFT on this box (3.267 s → 3.236 s
p50, a 0.9 % change inside noise; priority scheduling off was fastest at
2.759 s). Full tables in `bench/01/runs/COMPARISON.md`.

**4 — PASS.** `deploy/tier-a-vllm.service` exists and is explicitly marked
`DRAFT — UNTESTED` in its own header; it has never been started. `bench/01/`
holds every script used for a number in this file: `collect_sysinfo.sh` (A),
`idle/sample.sh` + `idle/summarize.py` (B), `vllm/serve.sh` + `vllm/check.sh` +
`vllm/probe.py` (D), and `loadgen.py` + `gpu_sample.sh` + `warmup.py` +
`floor_probe.py` + `compare_runs.py` (E), all documented in
`bench/01/README.md`.

### Also blocked, not run

**NGC container cross-check** (`nvcr.io/nvidia/vllm:26.08-py3`, and the
`RUNTIME=docker` path in `bench/01/vllm/serve.sh`): **blocked, not run — docker
socket permission denied, user not in the `docker` group.** The Docker client is
installed and the NVIDIA container toolkit packages are present
(`nvidia-container-toolkit 1.20.0-1`), but `docker info` in
`bench/01/sysinfo.txt` reports, verbatim:

```
Server:
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

`CLAUDE.md` forbids sudo, so this cannot be fixed from this session; it needs
Ryan to run `sudo usermod -aG docker ryan` and log in again. Every vLLM number in
this task therefore comes from the native `uv` venv at `/home/ryan/venvs/vllm`
(vLLM 0.28.0, Python 3.12), never from a container.

## Follow-ups for the next brief

Nothing below was done in task 01. Each is a concrete next action with the file
that holds the evidence.

- **Docker group, then the NGC container cross-check.** `sudo usermod -aG docker
  ryan` plus a new login session, then run `RUNTIME=docker STEP=7
  bench/01/vllm/serve.sh` against `nvcr.io/nvidia/vllm:26.08-py3` (vLLM 0.27.1,
  arm64 manifest confirmed, no NGC key needed) and compare to the native
  0.28.0 numbers. Evidence and the registry metadata:
  `bench/01/vllm/scoping.md` §2.1–2.2; the block: § Part A "Blocked / not run"
  and § Part D "Runtime".
- **Push credentials.** `origin` is the HTTPS remote
  `https://github.com/nayr974/Hexapod.git`, and this box has **no credential
  helper and no `~/.git-credentials`** (`git config --get credential.helper`
  exits 1), so a push from `gx10-1` has nothing to authenticate with. The handoff
  in `CLAUDE.md` ("Git is the channel between them") is blocked on this until it
  is fixed: an SSH remote plus a key, or a PAT in a gitignored `.env`, per
  `CLAUDE.md` § "Secrets go in `.env` files that are gitignored".
- **Part C, the 28 V power test.** Still entirely open — steps 1–5 of
  `docs/tasks/01-gx10-baseline-and-tier-a.md` § Part C, plus the wall-watt blanks
  in § Part B and § Part E of this file. Needs Ryan at the box with the 140 W
  adapter and a meter; the box itself reports no input power at all
  (`bench/01/idle/nodes.txt`).
- **Floor-classifier deadline: a product decision, not a flag.** On an idle
  server the floor turn takes **0.402 s** to first token and 0.537 s total
  (`bench/01/runs/final-60m/floor-probe-idle.txt`); under the robot-shaped load
  it took **>1 s every single time** — 292 of 292 across the four runs. Choose
  one before task 02 writes against it: widen the deadline, raise the floor
  turn's priority above the other background streams, move it to a small
  dedicated model, or drop the ambient cadence. See § Part E, "The floor
  classifier misses its 1 s deadline 100 % of the time".
- **Fix `bench/01/gpu_sample.sh`'s cadence.** Its 10 s interval aliases against
  the ambient stream's 10.0 s period and understates power, utilisation,
  temperature max and clock min. Sample at 1 Hz, or at an interval coprime with
  the traffic periods (10 / 20 / 30 s) — 7 s or 11 s would do. Every `gpu.csv` in
  `bench/01/runs/` is affected; the correction is in § Part E, "The 10 s GPU
  sampler aliases against the ambient stream".
- **Tuning candidates, all no-Docker and no-sudo**, from
  `bench/01/vllm/tuned-recipes.md` §6.3 and §7.1: run the thread's frozen
  `bench-matrix.sh` battery against the existing server so our number is
  comparable to the published ones; A/B `num_speculative_tokens` 2/3/4/5 on the
  MTP head; try DFlash2 (`z-lab/Qwen3.8-27B-DFlash2`, 3.85 GB, already supported
  by the installed vLLM 0.28.0 wheel); record box load and time-since-start with
  every run. None has been run on gx10-1.
- **`bench/01/vllm/ladder.md` names a stale PID.** Its "The server left running
  for Part E" section says PID 162738 / `bench/01/logs/vllm-final.log`; that
  process was stopped at 10:04 and the server now up is **PID 273403**
  (`bench/01/logs/vllm-final-run4.log`). `bench/01/runs/COMPARISON.md` records
  the supersession but `ladder.md` was not amended. Correct it, or leave the
  pointer in `COMPARISON.md` as the authority — but do not read `ladder.md`'s PID
  as current.
