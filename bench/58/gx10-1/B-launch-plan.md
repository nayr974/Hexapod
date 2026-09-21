# Task 58 Part B (C.4) on gx10-1: the launch plan

The launch is `deploy/qwen38-mia-recreate.sh`. Its header is the full record;
this file is the window's checklist. Written 2026-09-21 with arm C serving.
Only `bash -n` and `DRY_RUN=1` have been run.

## Approach: (a) through `start.sh --no-launch`

- **Why start.sh has to run.** `start.sh` rewrites vLLM's modules before every
  launch (`start.sh:563-620`):
  - it extracts nine modules from the image with `docker create`, `docker cp`
    and `docker rm`;
  - it runs MiaAI's five generators over them;
  - it bind-mounts the results read-only over the image's `vllm` package.

  It also derives the GPU utilisation and the `--memory` cap from MemTotal.
  Reproducing all of that ourselves would be option (b). That would be our own
  reimplementation, and Ryan ruled for "MiaAI's four as they ship, applied by
  its own start.sh, our deviations only on the argv".
- **How it runs.** `start.sh` runs from a `git archive` copy of commit
  `e74e7af9` in `STAGE_DIR`, under `env -i`, with gx10-2's `.env` copied in
  byte for byte. The copy's `start.sh` does the staging and writes
  `.last_launch.sh`.
- **The deviations.** Our script parses that written command (bash does the
  parsing and nothing is executed). It applies D1 to D6, prints the diff, and
  runs the result.
- **The clone is never written.**
- **Parts of start.sh we do not use:**
  - its launch: `--host 0.0.0.0` and `docker rm -f`;
  - its `pkill -f` of the watchdog (`start.sh:812`, `stop.sh:28`);
  - its foreground `docker logs -f`.
- **One pattern search we cannot remove.** `start.sh:414` runs
  `pgrep -f "ComfyUI/main.py"` even with `--no-launch`. It is a read and cannot
  match our own command lines, but removing it would mean editing start.sh.

## Deviations

| | what | how |
|---|---|---|
| D1 | loopback on 18300 | `--host 127.0.0.1 --port 18300`. MiaAI runs `--network host`, which makes docker discard any `-p`. gx10-2 bound the same way. This is weaker than the bridge + `-p` bind in exl3's deviation 1, so after the boot the script reads `ss` for :18300 and lists every listener the boot added. |
| D2 | `--served-model-name qwen3.8-flash-next` | start.sh already writes it (`:655`). Checked, not added. |
| D3 | `--name qwen38-flash` | Replaces the `.env`'s `vllm-t58-smoke` on the command line. |
| D4 | `--enable-log-requests` | **Applied.** start.sh supports `EXTRA_VLLM_ARGS` (`:218`, `:726`). The flag is inserted at that same slot, so the `.env` stays byte-identical. `--enable-prompt-tokens-details` is already written by start.sh (`:654`). |
| D5 | `--scheduling-policy priority` | **Applied**, same slot. `D5_PRIORITY=0` or `D4_LOG_REQUESTS=0` is the stated fallback if this build refuses the flag. |
| D6 | first boot `--restart no` | The watch only reads. `unless-stopped` is applied and read back by the `hexapod-restart-policy-qwen38-flash` transient `--user` service (`--expand-environment=no`, ceiling 2400 s). |

**Everything else is as gx10-2 served it**, and the script asserts each value:

- MTP 3 with the draft vocab
- fp8 KV cache and bfloat16 mamba state
- 262144 context, `MAX_NUM_SEQS` 4, 2048 batched tokens
- `HOST_RESERVE_GIB` 30
- `HF_HUB_OFFLINE=1` and `HF_HOME`, with the `/home/ryan/.cache/huggingface` mount
- `VLLM_PLE_PACKED_TABLE_DIR`, with the `/home/ryan/.cache/vllm` mount
- the V2 runner pin
- GMU 0.753 and `--memory 96g`

**`B-launch-command.sh` still shows GMU 0.786 and `--memory 100g`.** Those are
the values from attempts 1 and 2 at reserve 26. The file was never refreshed.
Attempt 3 served at 0.753 (its own `gpu_worker.py:919` line). gx10-1's MemTotal
equals gx10-2's (121.63 GiB), so start.sh will write 0.753 and 96g here too, and
the script refuses any other values.

**MiaAI's `memwatch.sh` runs unchanged**, as the `hexapod-memwatch-qwen38-flash`
service.

- It is an actor: it `docker stop`s the container if memory falls below its
  floors (6 GiB MemAvailable; 2 GiB MemFree while MemAvailable is under 10 GiB).
- Stop it with `systemctl --user stop`, and always before a graceful
  `docker stop`.
- It does not survive a reboot. Relaunch it by hand after one.

**start.sh's memory gate is run by hand**: MemAvailable must be at least
`--memory` + 4 GiB, and pressure is printed in the same read.

**The GPU-idle gate only reports.** gx10-1 always has two GPU co-tenants (the
remote desktop and a uv python), so start.sh's check would refuse forever. The
script refuses only on a `VLLM::` process.

## Window sequence

0. **Before the window, engine up.**
   - Run `DRY_RUN=1` for this script and for the receiver's arm 3.
   - Pull the repo so `bench/58/gx10-2/` carries gx10-2's corrected PLE
     manifest at 3a8ff99f. It is **not fetched here**, because this agent was
     not allowed network access or git writes.
1. **Announce** the outage (step line, `date -u`).
2. **Stop arm C.** Capture its identity first:
   `docker inspect qwen38-flash > bench/58/gx10-1/B-armC-identity-<ts>.json`
   Then:
   `docker stop -t 30 qwen38-flash`
3. **Get the image.**
   ```
   docker pull vllm/vllm-openai@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8
   docker tag vllm/vllm-openai@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8 vllm/vllm-openai:qwen38-flash-next
   IMAGE_ID_EXPECTED="$(docker image inspect vllm/vllm-openai:qwen38-flash-next --format '{{.Id}}')"
   ```
   The layer fingerprint must read `08e7f1c140f22bc80c1ff66e31edbcc4e9542830fe0558ff8c6d61ee8539a3c1`
   over 32 layers (sha256 over the RootFS digests, newline-joined, no trailing
   newline). The script's preflight recomputes it. The construction was checked
   here against the EXL3 image: its first 32 layers give `08e7f1c1…`, and all
   57 give `ef2522d9…`, so the check has been seen to fail.
4. **Create the HF target:**
   `mkdir -p /home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd`
5. **Receive the checkpoint.** Run `DRY_RUN=1` first:
   ```
   MODEL_REPO_DIR=models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4 \
   MODEL_REV=7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd RECEIVE_IMAGE=0 \
   IMAGE_TAG_EXPECTED=vllm/vllm-openai:qwen38-flash-next IMAGE_ID_EXPECTED=<step 3> \
   HF_CACHE=/home/ryan/.cache/huggingface deploy/qwen38-exl3-receive.sh checkpoint
   ```
   All 50 files must pass by size and sha256.
6. **Rebuild the packed table here** from the verified checkpoint. It is not
   received.
   - It runs on the host with no container: the system python has no numpy,
     and the brain's venv has numpy 2.5.2 (used read-only).
   - The out dir must not exist. The builder refuses a right-sized
     `.packed_u8` whose sidecar differs (`:88-91`).
   - It runs detached; read its log on a timer.
   ```
   test ! -e /home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4
   systemd-run --user --unit=hexapod-t58-ple-build --collect --expand-environment=no \
     -p StandardOutput=append:/home/ryan/Repos/Hexapod/bench/58/gx10-1/B-ple-build.log \
     -p StandardError=append:/home/ryan/Repos/Hexapod/bench/58/gx10-1/B-ple-build.log \
     /home/ryan/Repos/Hexapod/.venv/bin/python -B -u \
     /home/ryan/Repos/Qwen3.8-Flash-Next-Single-DGX-Spark/files/build_ple_packed_table.py \
     /home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd \
     /home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4
   cd /home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4 && \
     sha256sum -c /home/ryan/Repos/Hexapod/bench/58/gx10-2/T58-ple-table-MANIFEST.sha256
   ```
   **Both lines must match**: the binary `27fa5c08…63aa` and the sidecar
   `682f7178…9d77` (214 B).
   - A binary mismatch is **the genuine finding**. Stop there.
   - A sidecar-only mismatch means the path we passed differed from gx10-2's.
   - A match proves the build is deterministic and binds the table to our
     checkpoint. Nothing inside the table records which checkpoint it came from.
   - `682f7178…` was also derived independently here. Re-serialising the
     builder's `json.dump` with `snapshot` set to the revision gives it, and the
     same method with `"m"` reproduces gx10-2's first sidecar `f6666b15…` exactly.
   - Building with the image instead (`docker run --rm`, as start.sh does) is a
     container start. That is the operator's decision.
7. **Write `refs/main`.**
   `printf %s 7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd > …/refs/main`
   Then read it back: `[ "$(wc -c < …/refs/main)" = 40 ]`.
8. **Prove the offline lookup.** Without a container:
   `HF_HUB_OFFLINE=1 HF_HOME=/home/ryan/.cache/huggingface .venv/bin/python -c "from huggingface_hub import snapshot_download as s; print(s('local-inference-lab/Qwen3.8-Flash-Next-NVFP4'))"`
   (huggingface_hub 1.30.0). Doing the same inside the image means a
   `docker run --rm` one-shot. That is a **container start** and the operator
   decides; it is not run here.
9. **Stage.** Run `STAGE_ONLY=1 IMAGE_ID_EXPECTED=<id> deploy/qwen38-mia-recreate.sh`.
   Read the diff: it should show D1 to D6 and nothing else.
10. **Launch.** Run `IMAGE_ID_EXPECTED=<id> deploy/qwen38-mia-recreate.sh`.
    MemAvailable and pressure are printed at the start line.
11. **Read the engine's lines:**
    - the block and KV lines;
    - the PLE mmap line (320001536 rows × 90 B);
    - the bind read on :18300 and the listeners the boot added.
12. **Update the brain.** `BRAIN_PREFIX_BLOCK` follows **our** printed block,
    not gx10-2's 1664. Rescale `BRAIN_HISTORY_MAX_BLOCKS` to the same token
    span. Restart the brain at the three-clause quiet gate, with `git status`
    read in the same call.
13. **Prove the policy.** The policy log must end `DONE … exit 0`, and
    `docker inspect qwen38-flash --format '{{.HostConfig.RestartPolicy.Name}}'`
    must read `unless-stopped`. The memwatch unit must be active.

**The way back** (arm C):
```
systemctl --user stop hexapod-memwatch-qwen38-flash
docker stop -t 30 qwen38-flash
MTP_TOKENS=0 KV_CACHE_DTYPE=auto IMAGE=spark-exl3-qwen3.8-flash-next:local \
IMAGE_ID_EXPECTED=sha256:22579bd7fb0f3b2bbb578e2d961f5441d0471968e5f25670399fbbcf2fa3add3 \
MAX_MODEL_LEN=131072 MAX_BATCHED_TOKENS=8192 GPU_MEMORY_UTILIZATION=0.75 \
ENABLE_LOG_REQUESTS=1 SCHEDULING_POLICY=priority \
  deploy/qwen38-exl3-recreate.sh --enable-prompt-tokens-details
```

## gx10-2's warnings, carried

- **Hardlinks fail** unprivileged against root-owned files, and across docker
  mounts (EXDEV). With `HF_CACHE` pointed at the runtime's cache, the receiver
  lands files in place, so do not link.
- **A `dir/*` glob skips dotfiles** (`.gitattributes`). Count with `find` and
  diff the names against the manifest; the preflight does both for all 50.

## Not verified

- **Never run:** `STAGE_ONLY=1` and the real run.
- **Tested against a stand-in:** the transform was exercised only against
  gx10-2's `B-launch-command.sh`.
- **Flags on this build:** that it accepts D4 and D5 together with MTP 3 is
  unknown until the first boot.
- **Memory with arm C down:** MemAvailable is predicted at about 110 GiB
  against the gate's 100 GiB, but that was inferred from arm C's footprint
  (90.24 GiB GPU plus a 14.78 GiB cgroup, with MemAvailable at 10.15 GiB), not
  measured. Co-tenants on gx10-1 may also be larger than the ~7 GiB MiaAI
  budgets for in `HOST_RESERVE_GIB`.

## Boot 2: D7, MTP 0 (added 2026-09-21, after boot 1 served)

Why: boot 1 (MTP 3) holds back one whole 1,664-token block on every prefix-cache hit. Settled warm: prompt 16,493, floor 14,976 (9 x 1664), cached 13,312 (8 x 1664). The cause is vLLM's eagle trim (`drop_eagle_block`, single_type_kv_cache_manager.py:769-778, gated on use_eagle). Boot 2 changes one variable: MTP 0.

How: the stage's copy of `bench/58/gx10-2/B-smoke-boot.env` gets exactly one line changed, `MTP_NUM_SPECULATIVE_TOKENS=3 -> 0`. The committed .env stays as it is and is still sha256-checked. MiaAI's start.sh `--no-launch` then writes its own MTP-0 command into a separate stage, `~/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0`. Boot 1's stage is the live container's mount source, so it is never restaged under it.

What start.sh's MTP-0 path changes, from STAGE_ONLY 2026-09-21T18:22:44Z, diffed against the live `qwen38-flash`:
- `--speculative-config` is gone.
- The `--compilation-config` capture sizes go from [4,8,12,16] to [1,2,3,4]. The .env's `CUDAGRAPH_CAPTURE_SIZES=auto` is (1+K)*S.
- GMU 0.753 and `--memory 96g` are unchanged. The cap still binds (wish 97.40 vs cap 91.63). start.sh's KV estimate goes from 12.69 to 14.18 GiB.
- Nothing else changes. The -e env is identical, `VLLM_MTP_DRAFT_VOCAB` included. The 12 binds are identical apart from the stage dir. The nine patched modules have the same sha256 as boot 1's.

Lines (repo root):

    STAGE_ONLY=1 MTP_TOKENS=0 IMAGE_ID_EXPECTED=sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a deploy/qwen38-mia-recreate.sh
    systemctl --user stop hexapod-memwatch-qwen38-flash
    docker stop -t 30 qwen38-flash
    MTP_TOKENS=0 IMAGE_ID_EXPECTED=sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a deploy/qwen38-mia-recreate.sh

Expected: cached_tokens at the block floor. The block may move with MTP off: the recipe build printed 1600 at auto+MTP 2 and 800 at MTP 0. BRAIN_PREFIX_BLOCK follows boot 2's own printed "Setting attention block size" line, not 1664. `/metrics` should show no spec_decode counters.
Way back to MTP 3: stop the memwatch unit and the container the same way, then run the same file with `MTP_TOKENS` unset. That restages boot 1's dir, which nothing mounts by then. Delete neither stage dir while a container mounts it.

## D8: internal sockets on loopback (added 2026-09-21T19:11Z, security)

The problem: the engine runs under `--network host`. D1 keeps the API on 127.0.0.1:18300, but boot 2 also has 22 TCP listeners on high ports on the box's global IPv6 address, 2001:569:be2a:2700:9cd8:c054:b761:3c06. Query, 2026-09-21 ~19:05Z with boot 2 serving: `ss -Hltn | awk '{print $4}' | grep -c 2001:569`, which returned 22 (ports 34449 to 46741). ufw is reported disabled; `ufw status` needs root and was not re-read. Internal sockets carry pickled messages, so this is an RCE-class exposure. Arm C never had it: it ran on bridge networking with `-p 127.0.0.1:...`, which keeps internal sockets inside the container's own network namespace. The claim that these 22 sockets belong to the engine is inference: `ss -p` cannot see root's processes without privilege.

The change is `-e VLLM_HOST_IP=127.0.0.1` on the docker argv, placed just before the image. It is on by default (`D8_LOOPBACK_INTERNAL=1`), and `D8_LOOPBACK_INTERNAL=0` is the escape hatch. With D8 on, the default DRY_RUN argv differs from the live `qwen38-flash` in exactly one place: that `-e` is added. Config.Env adds VLLM_HOST_IP=127.0.0.1 and nothing else. Config.Cmd is equal (39 args). With `D8_LOOPBACK_INTERNAL=0`, the argv is byte-identical to the file before D8.

The post-boot check: every TCP listener the boot added (the difference between the before and after `ss -Hltn` reads) must be loopback. If one is not, the run prints "D8 DID NOT TAKE" and exits 15, and the container is left running for the operator to decide. The classifier is checked on every run against a set of 8 addresses it must flag and 5 it must pass. The block was also run in a harness against this box's real listeners: it flagged all 22 and set exit 15.

**Prediction: VLLM_HOST_IP alone probably will not close the 22.** This image's vLLM was not read (that needs a `docker cp`). What was read instead is upstream vllm 0.28.0 in ~/venvs/vllm. There, `get_ip()` returns VLLM_HOST_IP if it is set. Otherwise it returns the source address of a UDP connect to 8.8.8.8, which on this box is 192.168.200.1 (`ip route get 8.8.8.8`). None of the 22 is on that address. The address they are on is the first one `getent ahosts gx10-1` returns. That is torch Gloo's default device, which binds to the hostname's address unless `GLOO_SOCKET_IFNAME` is set. vLLM opens Gloo CPU groups, and the PLE offload process opens its own Gloo world (worker.py:129-134). The other knob is named in D8's header but not added: `GLOO_SOCKET_IFNAME=lo`. It is a torch variable, and this image's torch was not read either. If the boot exits 15, the prediction is confirmed.

### D8 amended: GLOO_SOCKET_IFNAME=lo added (2026-09-21T19:13:20Z, on planning's order)

D8 now carries two env entries, in this order, just before the image: `-e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo`. They share one default (on) and one escape hatch: `D8_LOOPBACK_INTERNAL=0` removes both. The argv check requires exactly these two as `-e` pairs when D8 is on, and no socket-address knob at all when it is off. The knobs it looks for are VLLM_HOST_IP, GLOO_SOCKET_IFNAME, VLLM_LOOPBACK_IP and TP_SOCKET_IFNAME. A written command that already carries any of them is refused. That refusal was tested: a copy of the mtp0 `.last_launch.sh` with `-e GLOO_SOCKET_IFNAME=eth0` inserted, run under DRY_RUN with a scratch STAGE_DIR, exited 3.

TP_SOCKET_IFNAME is not added. It configures TensorPipe for torch RPC, and nothing on this path uses torch RPC. A grep for `torch.distributed.rpc|tensorpipe|init_rpc|TP_SOCKET_IFNAME` over vllm 0.28.0, the staged modules and ple_offload/ in the mtp0 stage, and MiaAI's tree at e74e7af returns nothing. The image's own vLLM was not read.

The diff from the default DRY_RUN, taken at 2026-09-21T19:13:20Z, against the live `qwen38-flash`: the dry-run argv adds the two D8 entries to Config.Env (30 lines: 22 from the image, 8 from `-e`), and every live `-e` is present. Config.Cmd is equal (39 args). Against the pre-D8 argv, the only change is 4 elements (`-e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo`) after position 65. With `D8_LOOPBACK_INTERNAL=0`, the argv and the %q line are byte-identical to pre-D8.

The earlier "named but not added" prediction for Gloo is superseded. If the boot still exits 15 with both entries on, the cause is something neither of the two knobs covers, and the next step is to read the image's own vLLM and torch.
