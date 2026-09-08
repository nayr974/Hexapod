# Task 24 results: GLM-5.3-Flash on the pair

Two workers write this file, each under its own box heading. Raw output under
`bench/24/gx10-1/` and `bench/24/gx10-2/`.

## Restore list (gx10-1)

The robot's services on this box are **down for the day** on Ryan's word
("shut down the robot services for today", 2026-09-08) and are **not started
until Ryan says**. When he does, in this order, each waiting for the one before:

1. `systemctl --user start tier-a-vllm.service` — wait for
   `http://127.0.0.1:8000/health` 200 (prefix warm follows on its own).
2. gx10-2's three engines must be up first on the fabric arm the brain is
   still configured for: `brain.env` names `192.168.200.2` for Tier B, TTS
   and STT (commit 135f292; `make speech-remote SPEECH_HOST=10.0.0.46` if
   gx10-2's engines are back on Wi-Fi instead). The brain's barriers wait
   for TTS and STT there, 600 s each.
3. `systemctl --user start brain.service` — wait for
   `http://127.0.0.1:18792/health` 200; the Pi's app reconnects on its own
   (sockets on `192.168.88.1:18792` and `:18800`), as it did at 02:20Z.

Nothing else was disarmed. The nightly window at 08:45Z will find no brain;
that is recorded in task 21 Part C's write-up, not fixed here.

## gx10-1 (node 1)

### Part A: the services down

Stopped at 03:07:10Z (`brain.service`) and 03:07:15Z (`tier-a-vllm.service`),
both by the orchestrator, no sudo; the three local speech units were already
inactive since task 19. Raw: `bench/24/gx10-1/01-part-a-stop.txt`.

| | before | after |
|---|---|---|
| MemFree | 43.5 GB | 104.9 GB |
| MemAvailable | 57.2 GB | 118.6 GB |
| GPU resident processes | Tier A EngineCore 55,915 MiB; gnome-remote-desktop 449 MiB | gnome-remote-desktop 449 MiB (the desktop session, noted, not killed) |
| free disk on `/` (holds `/var/tmp`) | | 624 GB of 916 |

The Pi's app keeps reconnecting to `192.168.88.1`; that is fine and left alone.

### Part C.1: the NCCL environment

Written 2026-09-08 by the `gx10-1` worker. Everything here is read-only on this
box: no sudo, no `systemctl`, no container run, no pull. Raw:
`bench/24/gx10-1/00-fabric-rdma-probe.txt` (probe at 03:09Z).
Output: **`bench/24/env.sh`** and **`bench/24/env-diff.md`**.

#### What the fabric actually is on this box

`ibdev2netdev` (probe [1]) and `ibdev2netdev -v` (probe [2]):

| RDMA device | PCI | netdev | state | IP | MTU | RoCE `active_mtu` |
|---|---|---|---|---|---|---|
| `rocep1s0f0` | `0000:01:00.0` | `enp1s0f0np0` | **ACTIVE** | `192.168.200.1/30` | **9000** | 4096 |
| `roceP2p1s0f0` | `0002:01:00.0` | `enP2p1s0f0np0` | **ACTIVE** | `192.168.201.1/30` | **9000** | 4096 |
| `rocep1s0f1` | `0000:01:00.1` | `enp1s0f1np1` | DOWN | — | — | — |
| `roceP2p1s0f1` | `0002:01:00.1` | `enP2p1s0f1np1` | DOWN | — | — | — |

All four are MT4129 (ConnectX-7), fw `28.45.4028`, `link_layer: Ethernet`. The
two DOWN ones are the second, empty QSFP cage. MTU is 9000 on both live NICs
(`maxmtu 9978`), as the brief requires; the RoCE `active_mtu` of 4096 is the
largest IB MTU that fits inside it. One GPU: `NVIDIA GB10`,
`GPU-369354c8-7716-2b74-31df-6f2762370846`.

#### The GID table, and why `NCCL_IB_GID_INDEX` stays unset

The drift finding, quoted, is `docs/tasks/drafts/pair-launch-plan.md:182`:

> \| `NCCL_IB_GID_INDEX` \| `3` \| **leave unset** — GID indexes drift when
> interface events reshuffle the table (3→4 within 30 min observed); a pinned
> index hangs the TP handshake silently on one HCA \|

and it is restated at `docs/results/17-gx10-2-baseline-and-speech-box.md:872-873`:

> The launcher sets `NCCL_IB_GID_INDEX=3` where the dual-HCA note says leave it
> unset (indexes drift, and a pinned one hangs the TP handshake silently)

**This box confirms it independently, and shows the recipe's pinned index is
already wrong here.** `show_gids` (probe [5]) and
`/sys/class/infiniband/*/ports/1/gid_attrs/types/*` (probe [6]) agree; the table
has the same shape on both ACTIVE devices:

| idx | GID | kind | RoCE ver |
|---|---|---|---|
| 0 | `fe80::32c5:99ff:fe3f:6ad6` | IPv6 link-local, EUI-64 from the MAC | **v1** |
| 1 | `fe80::32c5:99ff:fe3f:6ad6` | same | **v2** |
| 2 | `fe80::6ddd:3a6f:b03a:68db` | IPv6 link-local, kernel stable-privacy | **v1** |
| 3 | `fe80::6ddd:3a6f:b03a:68db` | same | **v2** ← the recipe pins this |
| 4 | `::ffff:192.168.200.1` | IPv4-mapped | **v1** |
| 5 | `::ffff:192.168.200.1` | IPv4-mapped | **v2** ← the one NCCL must pick |

(`roceP2p1s0f0` is identical with `…:6ada`, `fe80::b51e:7cba:f36e:accd` and
`::ffff:192.168.201.1`.)

The launcher's `NCCL_IB_GID_INDEX=3`
(`launch-glm53-vllm-tp2-dflash2.sh:77`) therefore selects an **IPv6 link-local**
GID on this box, not the routable IPv4 RoCE v2 GID it means to. The index that
is correct *today* is **5** — and it is 5 only because the kernel has given each
fabric NIC a second, stable-privacy `fe80::` address (visible in probe [7]: two
`fe80::` per NIC). Those extra addresses are exactly the "interface events
reshuffle the table" the finding names. Pinning 5 would be as brittle as pinning
3, and the failure mode is a silent hang, not an error.

So `bench/24/env.sh` does `unset NCCL_IB_GID_INDEX` (explicit `unset`, not merely
"not set", because the launcher passes `-e` through from the operator's shell)
and selects the GID **by content** instead — stable across any reshuffle:

```
NCCL_IB_ROCE_VERSION_NUM=2   # v2, not v1        -> narrows {0..5} to {1,3,5}
NCCL_IB_ADDR_FAMILY=AF_INET  # IPv4, not link-local IPv6 -> narrows to {5}
NCCL_IB_ADDR_RANGE=192.168.200.0/23  # our fabric only
```

NCCL's own default for the index is `-1` = automatic; its error path prints
*"HINT: To confirm and fix the problem, you can set `NCCL_IB_GID_INDEX=-1` to
enable automatic detection"* (strings of `libnccl.so.2` 2.30.7, probe [14]).
Leaving it unset **is** that automatic path.

#### Two corrections to what the brief asked for

1. **`NCCL_IB_ADDR_RANGE` is not a list.** The brief asked for
   `192.168.200.0/30,192.168.201.0/30`. NCCL takes one `<address>/<prefixlen>`:
   it finds the first `/`, terminates the address there and `strtol`s the rest.
   Given the comma form it would parse `192.168.200.0/30` and **silently discard
   the second range** — which excludes `192.168.201.1`, the GID on the second
   HCA, and so quietly defeats `NCCL_IB_MERGE_NICS=1`. `libnccl.so.2` carries one
   scalar format string for it (`NCCL_IB_ADDR_RANGE set by environment to %s`)
   and no list-parse error, unlike genuinely list-valued vars such as
   `NCCL_NET_FORCE_MERGE` (probe [14]).
   **Chosen instead: `192.168.200.0/23`**, which spans
   `192.168.200.0`–`192.168.201.255` — both `/30`s exactly and nothing else. It
   still excludes the house LAN `10.0.0.0/24`, the robot's head link
   `192.168.88.0/24` and `docker0` `172.17.0.0/16`, which is the whole reason for
   setting the variable. It is also correct under the list reading, so it is safe
   either way.
2. **`MASTER_PORT` is 29521, not 25440.** `pair-launch-plan.md` section 5's
   `25440` is the *DeepSeek* recipe's port. This task follows the GLM recipe,
   whose `launch-glm53-vllm-tp2-dflash2.sh:51` sets `MPORT="29521"`. `MASTER_ADDR`
   is `192.168.200.2` — node 0 is `gx10-2`, on the first fabric subnet, so the
   rendezvous goes over the DAC and not over Wi-Fi. API port `8000`.

#### The launcher does not read the environment

Read at `~/Repos/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark`, commit
`050081dc41ce6edd4d3f15fa19dc3410ba4210e3` (2026-09-02). Only `MODEL_HOST_PATH`
and `ALLOW_MODELOPT` are overridable (`${VAR:-default}`). `HEAD_IP`
(`192.168.192.2`), the per-rank `HOST_IP` (`192.168.192.2` / `192.168.192.4`),
`MPORT`, and the whole `-e NCCL_…` block are **hardcoded**. So `bench/24/env.sh`
is consumed by an adapted wrapper for Part D, not by the stock script; the stock
script's fabric values are the upstream author's `192.168.192.0/24`, which does
not exist here. That is a Part B.4 "step that needs adapting" and is flagged
here because it is the reason Part C.1's output is an env file at all.

#### `bench/24/env.sh`, what it sets and why

Every line in the file carries its own reason and source; this is the summary.

| variable | value | source |
|---|---|---|
| `NODE_RANK` | `1` | **the one line that differs**; gx10-2 sets `0` |
| `VLLM_HOST_IP` | `192.168.200.1` | derived from `NODE_RANK` |
| `VLLM_HEADLESS` | `--headless` | derived from `NODE_RANK` |
| `MASTER_ADDR` / `MASTER_PORT` | `192.168.200.2` / `29521` | brief + recipe `:51` |
| `VLLM_API_PORT` | `8000` | recipe; brief Part D polls `/health` there |
| `NCCL_IB_HCA` | `rocep1s0f0,roceP2p1s0f0` | `ibdev2netdev`, both ACTIVE devices |
| `NCCL_IB_MERGE_NICS` | `1` | plan §6 — the +64 % busbw setting; recipe says `0` |
| `NCCL_SOCKET_IFNAME` | `enp1s0f0np0` | brief: "the first fabric NIC" |
| `GLOO_SOCKET_IFNAME`, `TP_SOCKET_IFNAME`, `MN_IF_NAME` | `enp1s0f0np0` | plan §6; recipe `:80-81` |
| `NCCL_IB_GID_INDEX` | **`unset`** | plan `:182`, the drift finding |
| `NCCL_IB_ROCE_VERSION_NUM` / `NCCL_IB_ADDR_FAMILY` | `2` / `AF_INET` | recipe `:78`; selects GID by content |
| `NCCL_IB_ADDR_RANGE` | `192.168.200.0/23` | both `/30`s in one CIDR — see correction 1 |
| `NCCL_NET` / `NCCL_IB_DISABLE` | `IB` / `0` | plan §6; recipe `:76` |
| `NCCL_CROSS_NIC`, `NCCL_NVLS_ENABLE`, `NCCL_CUMEM_ENABLE`, `NCCL_IGNORE_CPU_AFFINITY` | `0,0,0,1` | plan §6; recipe `:82-83` |
| `NCCL_DEBUG` | `WARN` | brief Part C.1, "for the first boot" |
| `TORCH_NCCL_ASYNC_ERROR_HANDLING` | `1` | recipe `:84` |
| `NCCL_NET_GDR_LEVEL` | **not set** | neither plan nor recipe sets it; on GB10 the GPU memory *is* host unified memory on the same SoC as both NIC domains, so the default already permits GDR. Setting it is tuning ahead of a baseline. |

Why the bare device names and not a prefix: `NCCL_IB_HCA` matches by **prefix**,
and `rocep1s0f0` is not a prefix of `rocep1s0f1`, so this list selects exactly the
two ACTIVE devices and cannot pick up the two DOWN ones on the empty cage. A bare
`roce` would match all four.

#### Keeping the two boxes' copies identical — `bench/24/env-diff.md`

There is no SSH key between the boxes and neither worker may touch the other's
box, so `diff <(ssh …)` is not available. The mechanism is git: `gx10-1` commits
`bench/24/env.sh`, `gx10-2` commits `bench/24/gx10-2/env.sh`, and either worker
or the planning session runs `diff -u bench/24/env.sh bench/24/gx10-2/env.sh`.
**The expected output is exactly one changed line**, `export NODE_RANK=1` →
`export NODE_RANK=0`; every other per-box value is derived from `NODE_RANK`
inside the file so it never shows in the diff.

`gx10-2`'s `ibdev2netdev` output is **not in the repo** — grepping `bench/` and
`docs/results/` for `roce` finds it only for `gx10-1`. What is recorded for
`gx10-2` (`bench/17/pair/netplan-gx10-2.yaml:15-16`) is the same two netdev names
at the same two PCI addresses, `0000:01:00.0` and `0002:01:00.0`, and the
`mlx5_core` RoCE name is derived from that same naming — so the device names must
match. **That is a derivation, not a measurement**, and a diff of two identical
files cannot prove it. So `env.sh` section 7 defines `hexapod_env_check`, which
runs on source and asserts, on whichever box sourced it, that both named RDMA
devices are present and `Up` and that both fabric NICs are at MTU 9000. It only
warns — never exits, because the launcher runs under `set -e`. On this box:

```
$ ( set -eu; . bench/24/env.sh )
env.sh: fabric check OK on gx10-1, NODE_RANK=1
```

The equivalent line from `gx10-2`'s launch log is the proof the diff cannot give,
and belongs under the `gx10-2` heading.

#### Not done, and why

- **The image's NCCL version was not read.** `docker image inspect
  ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2` → *"No such image"* at
  03:09Z; the image is not pulled on this box yet and this part is forbidden to
  pull. Read it after Part B.1 lands the image, with
  `docker run --rm --entrypoint sh <image> -c 'python -c "import
  torch;print(torch.cuda.nccl.version())"'`. The only NCCL on the box is in the
  uv cache from earlier tasks' venvs (2.29.7 and 2.30.7); those are **not** the
  image's and were used only to read NCCL's env-var semantics.
- **Nothing was launched, tested or applied.** No NCCL test, no container, no
  `netplan`, no change to `gx10-2`.
- **`NCCL_IB_MERGE_NICS=1` is unverified here.** Whether the two HCAs actually
  fuse shows up in the first boot's log; `NET/IB : Skipping makeVDevice,
  NCCL_IB_MERGE_NICS=0` is the string that says they did not (probe [14]). Grep
  the Part D log for it.

#### Reconciliation with gx10-2's reference (03:20Z)

The planning session made gx10-2's `bench/24/env.sh` (commit 9e5f2ee) the
reference for both boxes, so the file this box sources is that one, unchanged;
the version this box's agent wrote independently is kept as
`bench/24/gx10-1/env.sh.proposed`. The two were written without sight of each
other and agree on everything that matters: the same two RDMA devices
`rocep1s0f0,roceP2p1s0f0`, `NCCL_IB_MERGE_NICS=1`, `NCCL_IB_GID_INDEX` unset
with `ROCE_VERSION_NUM=2` and `ADDR_FAMILY=AF_INET` selecting the GID by
content, the same port 29521, `NCCL_SOCKET_IFNAME=enp1s0f0np0`, and the same
finding that `NCCL_IB_ADDR_RANGE` takes one prefix, not a list (gx10-2 chose
`/22`, this box `/23`; both cover exactly the two /30s and nothing else on this
box). The reference takes the rank as `source bench/24/env.sh <0|1>`, so the
file is byte-identical on both boxes and the diff is empty; the rank and host
address come from the argument. What the proposed file adds and the reference
lacks is a self-check at source time (both RDMA devices Up, both MTUs 9000,
GID index still unset) — worth folding in later, not now.

Verified on this box, not copied: `ibdev2netdev`'s first Up device is
`rocep1s0f0 ==> enp1s0f0np0`, `ip -br addr` shows it at 192.168.200.1/30, and
`ip route get 192.168.200.2` leaves by it. Sourcing the reference with rank 1
in bash gives `VLLM_HOST_IP=192.168.200.1 HEADLESS=--headless
HEAD_IP=192.168.200.2 MPORT=29521 NCCL_SOCKET_IFNAME=enp1s0f0np0
NCCL_IB_HCA=rocep1s0f0,roceP2p1s0f0 GID=unset RANGE=192.168.200.0/22`.

---

## gx10-2 (node 0)

Box: `gx10-2`, `192.168.200.2` on the fabric, `10.0.0.45` wired /
`10.0.0.46` Wi-Fi on the LAN. Kernel `6.17.0-1032-nvidia`.

### Restore list (gx10-2) — read this first

The robot's speech engines on this box are **stopped**. They are **not
started again until Ryan says so.** When he does, in this order, waiting for
each to be healthy before the next — the units enforce it themselves with
`ExecStartPre` health gates, but only on a cold start:

```
systemctl --user start tier-b-vllm        # then http://192.168.200.2:8004/health
systemctl --user start tts-qwen3-vc       # then http://192.168.200.2:8013/health
systemctl --user start stt-nemo-speech    # then :18801 listening
```

`HEXAPOD_BIND_ADDR` is `192.168.200.2` (the fabric) as of `bba2a6a`. If the
fabric is down when the robot is wanted back, set it to `10.0.0.46` in
`deploy/gx10-2/box.env` first and the same three commands apply. No firewall
rule is involved on either address.

`gx10-1` also has to restart its brain; that is its worker's half.

### Part A: the robot's services down

Stopped 03:06:53–03:07:06Z on Ryan's word, relayed by the planning session
("shut down the robot services for today") and given directly in this
session earlier the same night.

| unit | stop took | end state |
|---|---|---|
| `tts-qwen3-vc` | 1.763 s | `inactive` (`Result=success`) |
| `stt-nemo-speech` | 10.309 s | **`failed` (`Result=timeout`)** |
| `tier-b-vllm` | 1.041 s | `inactive` (`Result=success`) |

Stopped in dependency order — dependents first — so nothing was killed while
something still gated on it.

**The STT `failed` is expected and is not a fault.** `TimeoutStopSec=10` and
the engine does not exit on `SIGINT`, so systemd `SIGKILL`s it at the
deadline and records a timeout. 10.309 s is that ceiling to the millisecond.
This is task 21 D.1's bounded stop working as designed; the alternative was
the 60 s stop this box used to pay. It matters here only because a reader
scanning for red would otherwise stop on it.

| | before (03:06:44Z) | after (03:07:22Z) |
|---|---|---|
| `MemFree` | 80.8 GiB | **115.9 GiB** |
| `MemAvailable` | 86.1 GiB | 121.2 GiB |
| GPU resident | 4 processes, 26.5 GiB | **1 process, 459 MiB** |

35.1 GiB of memory returned and the GPU cleared but for **PID 13760, 459
MiB — the desktop session**, which the brief says to note and not kill. It
is noted: the recipe wants the whole box, and that 459 MiB is the one thing
on the GPU that this task does not free.

Engine ports `8004`, `8013`, `18801`: all gone.

### Part B: the inputs

#### B.1 The image — in, digest matched at every stage

```
$ docker manifest inspect -v ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2   # BEFORE the pull
Digest:  sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6
brief:   sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6
MATCH
```

Pulled 03:08:02–03:17:41Z (9 min 39 s), and the landed image checked
against its own metadata rather than against the pull's summary line:

```
RepoDigest:   sha256:4def0ef6…abe85a6
Image Id:     sha256:4def0ef6…abe85a6
Size:         14,204,578,186 bytes (13.23 GiB)
Architecture: arm64 / linux
```

**Registry-before-pull == pull output == landed `RepoDigest` == the brief.
Match on all four.** `bench/24/gx10-2/image.txt`.

The brief asks for the digest "recorded from the registry before the pull, as
task 17 did", and the reason task 17 did it is worth restating: reading the
digest only *after* a pull tells you what you got, not whether it is what was
published when you asked. The two readings bracket the download.

#### B.2 The checkpoint — BLOCKED, and not worked around

**`drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock` cannot be
downloaded by this box. It is a gated repository.**

```
$ hf download drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock \
      --local-dir /var/tmp/glm-5.3-flash-nvfp4
Warning: You are sending unauthenticated requests to the HF Hub.
Error: Access denied. This repository requires approval.
```

Asked the Hub directly what kind of block it is, rather than guessing from
the message:

| repo | gated | private |
|---|---|---|
| `drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock` | **`auto`** | no |
| `incoai/GLM-5.3-Flash-DFlash2` (drafter) | no | no |
| `RedHatAI/GLM-5.3-Flash-NVFP4` (recipe default) | no | no |

`gated=auto` means the terms have to be accepted once on the model's Hub
page, after which access is granted automatically — then a token. There is
no `HF_TOKEN` in the environment and no `~/.cache/huggingface/token` on this
box.

**This is Ryan's step, settled 2026-09-08:** accept the terms on the model
page with his Hub account, and place a read token in
`~/.config/hexapod/hf.env`, mode 600, **on both boxes** — `gx10-1`
downloads its own copy and is blocked identically. The file is handled the
way `speech-box.env` is: gitignored, never in a commit, a log, a results
file or a message.

**This box holds at B.2 until the planning session says the token is
there.** Everything after it in Part B is done, so the hold costs nothing
but the download itself.

**The checkpoint was not switched and will not be.** The brief is explicit
that the switch is Ryan's, and the two ungated alternatives above make
switching easy enough to be tempting — which is exactly why it is written
down here instead of done.

#### B.3 The drafter — in

```
incoai/GLM-5.3-Flash-DFlash2 -> /var/tmp/models/GLM-5.3-Flash-DFlash2
2.2 GB, 18 files, config.json + model.safetensors
```
2.2 GB matches the recipe's stated size.

#### B.4 The SM121 patch — in, and byte-identical

```
docker/sparse_attn_indexer_kpool_sm121.py -> ~/patches/sparse_attn_indexer_kpool.py
sha256 8a3ecfb0bab2441dd7417ed00a10d142191496149f88e5fe79fcfaea4b160980  (both)
46,355 bytes
```

#### B.5 The repo

```
github.com/tonyd2wild/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark
commit 050081dc41ce6edd4d3f15fa19dc3410ba4210e3   (2026-09-02T13:55:35-04:00)
~/build/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark
```

`chat_template_mm.jinja`, sha256
`e5762d409477a68783c262719330ee9b72790d124c3cf1baf2398985f2596d95`, is in
the repo and gets copied into the weights directory once the weights exist.

#### What the launcher needs adapted to this fabric

Read from `launch-glm53-vllm-tp2-dflash2.sh` at `050081d`. Everything below
is a real difference between the shipped script and this pair, not a
preference.

| # | the launcher ships | ours must be | why |
|---|---|---|---|
| 1 | `HEAD_IP=192.168.192.2` | `192.168.200.2` | their fabric, not ours |
| 2 | rank 0 `192.168.192.2`, rank 1 `192.168.192.4` | rank 0 `192.168.200.2` (gx10-2), rank 1 `192.168.200.1` (gx10-1) | our /30s |
| 3 | `NCCL_IB_HCA=rocep1s0f0` | `rocep1s0f0,roceP2p1s0f0` | the QSFP cage is **two** virtual NICs on two PCIe domains; one cable, both up. Task 17: ~98 Gb/s with one, 161 Gb/s with both |
| 4 | `NCCL_IB_MERGE_NICS=0` | `1` | the setting that buys that +64 % |
| 5 | `NCCL_IB_GID_INDEX=3` | **unset** | the pin is *wrong on this pair*, not merely risky — see below |
| 6 | `NCCL_IB_ADDR_RANGE=192.168.192.0/24` | `192.168.200.0/22` | must cover both `192.168.200.0/30` and `192.168.201.0/30` |
| 7 | `NCCL_SOCKET_IFNAME=enp1s0f0np0` (+ GLOO/TP/MN) | correct on gx10-2; **must be re-read on gx10-1** | the recipe's own warning is that wrong NIC names fail *silently*; the task 17 plan says not to assume `rocep1s0f0`, and that applies to netdevs too |
| 8 | `MODEL_HOST_PATH=/var/tmp/models/GLM-5.3-Flash-NVFP4-redhat` | `/var/tmp/glm-5.3-flash-nvfp4` | **the shipped default does not match the recipe's own README or our brief.** Setting it explicitly is not optional |
| 9 | refuses a ModelOpt checkpoint unless `ALLOW_MODELOPT=1` | see below | Ryan's abliterated build may trip this |
| 10 | `--host 0.0.0.0` for the API server | a decision, see below | this box's standing rule is never `0.0.0.0` |

**On #5 — the GID pin is demonstrably wrong here, and it would have failed
silently.** Task 17 recorded this hazard as drift (indexes moving 3→4 within
30 minutes). On this pair it is worse than drift: **the two boxes do not
have the same GID table**, so no single pinned value can be right at both
ends.

`gx10-2`, `rocep1s0f0` port 1, read 2026-09-08:

```
idx 0  fe80::32c5:99ff:fe3f:0300   IB/RoCE v1
idx 1  fe80::32c5:99ff:fe3f:0300   RoCE v2
idx 2  ::ffff:c0a8:c802            IB/RoCE v1     (= 192.168.200.2)
idx 3  ::ffff:c0a8:c802            RoCE v2        (= 192.168.200.2)
```

`gx10-1`, same device, reported by its worker after re-reading its own box:
**index 3 is an IPv6 link-local GID** — the kernel added a stable-privacy
`fe80::` to each of its fabric NICs, which pushes the IPv4-mapped entries
later, and its IPv4 RoCE v2 GID is at **index 5**.

So the recipe's `NCCL_IB_GID_INDEX=3` is exactly right on this box and
exactly wrong on the other. Pinning it would hand rank 0 its IPv4 RoCE v2
GID and rank 1 a link-local IPv6 one, and the task 17 plan's finding is that
this hangs the TP handshake *silently* rather than erroring — a first boot
that looks like the recipe's documented 36 minutes of JIT tuning and never
ends. With the watchdog patience of 60 minutes the brief sets, that is an
hour lost to a one-line default.

Left unset, NCCL picks the matching RoCE v2 GID per device on each box.

**This is the concrete case for the rule the two workers followed: each box
re-read its own names rather than copying the other's.** gx10-1 confirmed
`ibdev2netdev` and `ip -br a` match `gx10-2`'s exactly — so `env.sh` needs no
per-box NIC changes — and in the same pass found the one thing that is *not*
symmetric. Had either of us assumed, the asymmetry that matters would have
been the one nobody looked at.

**On #9, and it is the one to read before launching.** The launcher refuses
to start if the checkpoint's `quantization_config.quant_method` is
`modelopt`, and its own comment gives the reason: those builds emit
intermittent corrupted token IDs (vLLM #54150), measured at 4/9/8 U+FFFD on
a Hangul probe against 0/0/0 for the RedHatAI build, and the corruption "is
nearly invisible in English prose and only bites inside tool-call blocks, so
it will not announce itself at boot." The comment names "the legacy/
abliterated builds" as the case for overriding `MODEL_HOST_PATH`.

Ryan's chosen checkpoint is an abliterated build. **Whether it is a ModelOpt
quant cannot be known until it downloads**, and the brief already says to
stop rather than switch if it corrupts tokens where the recipe warns.
`ALLOW_MODELOPT` is therefore deliberately **not** set in `bench/24/env.sh`.
If the guard fires, that is a decision for Ryan with this paragraph in front
of him, not a flag for a worker to add at 3am.

**On #10 — RULED, 2026-09-08. The `0.0.0.0` bind stands, as a named
exception to task 17 Part C.1.**

The launcher binds the OpenAI server to `0.0.0.0` inside `--network host`.
Task 17 C.1 set the rule that engines on this box bind one named interface
and never `0.0.0.0`. The planning session ruled the bind stands for this
bench container: it is torn down in Part F rather than being a service, and
the three-address need is real — the brief wants node 0 reachable on
`10.0.0.45`, `10.0.0.46` and the fabric at once.

**The exposure, stated rather than implied.** For as long as the bench runs,
**an unauthenticated GLM-5.3-Flash is open to the LAN on `:8000`.** No key,
no bearer token, no filter in front of it — and since 2026-09-07 there is no
packet filter on this box at all (ufw disabled, the nftables ruleset does
NAT and MSS clamping only). That is a wider exposure than the three speech
engines ever had: those were keyed in task 22, and this is not. Anything on
`10.0.0.0/24` can send it prompts and spend the pair's GPU for the day.

Three things bound it, and they are the reason the ruling is reasonable
rather than the reason it is free:

- it lives only as long as Part D through Part F, hours not days;
- the LAN is Ryan's house network, the same judgement task 17 C.1 recorded
  for the speech engines before they were keyed;
- **Part F must actually tear it down.** That is now the security control,
  not a tidiness step, and it is why teardown is an acceptance criterion.

If the bench ever becomes something that outlives a session, this exception
expires with it and the model wants a key the way the engines got one.

**Two things that need no adaptation, worth recording because they were
checked.** The launcher already runs `docker run --gpus all -d --name
vllm_glm53 --restart no` — **no `--rm`**, so tonight's lesson about a hang
leaving its log is already satisfied by the shipped script. And it uses
`--network host`, so the container publishes no ports and Docker's NAT
chains are not involved at all — the `flush ruleset` hazard from tonight's
first incident cannot touch this bench.

### Part C.1: the NCCL environment

`bench/24/env.sh`, 87 lines, identical on both boxes except `NODE_RANK` and
`VLLM_HOST_IP`. Every line that differs from the recipe carries a `CHANGED:`
marker and its reason inline, so the diff against the shipped launcher is
readable from the file itself. `bash -n` clean.

MTU stays 9000 on both ends. The recipe says 1500 is fine; ours is jumbo and
verified end to end (`ping -M do -s 8972` between the boxes), and nothing in
NCCL needs telling.
