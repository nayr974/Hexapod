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

#### B.1 The image — digest matches, pull in progress

```
$ docker manifest inspect -v ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2   # BEFORE the pull
Digest:  sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6
brief:   sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6
MATCH
```

Recorded from the registry before pulling, as task 17 did. Pull started
03:08:02Z. `bench/24/gx10-2/image.txt`.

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
| 5 | `NCCL_IB_GID_INDEX=3` | **unset** | task 17 recorded GID indexes drifting 3→4 within 30 min; a pinned index hangs the TP handshake silently on one HCA |
| 6 | `NCCL_IB_ADDR_RANGE=192.168.192.0/24` | `192.168.200.0/22` | must cover both `192.168.200.0/30` and `192.168.201.0/30` |
| 7 | `NCCL_SOCKET_IFNAME=enp1s0f0np0` (+ GLOO/TP/MN) | correct on gx10-2; **must be re-read on gx10-1** | the recipe's own warning is that wrong NIC names fail *silently*; the task 17 plan says not to assume `rocep1s0f0`, and that applies to netdevs too |
| 8 | `MODEL_HOST_PATH=/var/tmp/models/GLM-5.3-Flash-NVFP4-redhat` | `/var/tmp/glm-5.3-flash-nvfp4` | **the shipped default does not match the recipe's own README or our brief.** Setting it explicitly is not optional |
| 9 | refuses a ModelOpt checkpoint unless `ALLOW_MODELOPT=1` | see below | Ryan's abliterated build may trip this |
| 10 | `--host 0.0.0.0` for the API server | a decision, see below | this box's standing rule is never `0.0.0.0` |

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
