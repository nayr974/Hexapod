# Results 194: the QAD NVFP4 engine swap -- stage 1, the download

Box: gx10-1 (the engine's box). Brief:
`docs/tasks/194-the-qad-nvfp4-engine-swap.md` (read from `origin/main`; the
live tree is deliberately held at `96ed5593`, so the brief is not in the
working copy). Stage 1 only: the download, and checklist items 1 and 2 read
off the files before any boot. Stages 2-5 have their own headings below, each
one line, so the next writer appends.

**No audit row moved**, and none should: 194 changes the ENGINE under the
robot and not a faculty, so nothing in `docs/architecture/personality.md`
has a different status tonight than it had this morning. Brief 194 says
"Serves: none" for the same reason. The behaviour effect -- whether the QAD
distillation reads as coherent as the checkpoint it replaces -- is read in
stage 4 by Ryan's judgement and the frozen suite, and only that read can move
a row.

Provenance: every figure here was measured on gx10-1 by the orchestrating
session between 22:38Z and 22:56Z on 2026-10-15 unless the line says
otherwise. `file:line` citations were re-read at 2026-10-15 22:5xZ. Nothing
over 5 MB went under `bench/`; the raw records are listed in section 9.

---

## 1. The decision that changed before anything was downloaded

Ryan offered to plug the direct LAN cable in for the download. Two
measurements said not to, and they are the first thing in this file because
they changed what was done, not just what was reported.

### 1.1 There is exactly ONE Ethernet port on this box and it IS the Pi's head link

`enP7s7`, `192.168.88.1/24`, NetworkManager connection `Wired connection 3`:

| property | value |
|---|---|
| `ipv4.method` | `manual` |
| `ipv4.gateway` | empty |
| `ipv4.never-default` | `yes` |
| carrier | up, 1000 Mb/s |
| routes | one link route, metric 100 |

The only other addressed interface is Wi-Fi `wlP9s9`, `10.0.0.44/24`, which
holds the sole default route (`default via 10.0.0.1 dev wlP9s9 proto static
metric 600`). `docker0` is down. The ConnectX fabric interfaces are absent
from `/sys/class/net` entirely since the fabric was removed -- not down,
absent.

So a cable into this box's port is not an additional path, it is a
REPLACEMENT for the brain-to-robot link. And had it come up DHCP on
`10.0.0.0/24` it would also have been a second interface claiming that
subnet: the 2026-10-12 gx10-2 shape, where the wire won on metric and
blackholed the box -- except here it would have taken the head link with it.

### 1.2 The Wi-Fi was already fast enough, measured rather than assumed

A 400 MiB ranged GET of the real shard (`model-00013-of-00021.safetensors`)
returned HTTP 206 in 4.17 s: **100.6 MB/s**. At that rate 95.2 GiB is 16-20
minutes. The body was written to tmpfs and removed; it never touched the
engine's NVMe, because measuring the link must not pre-pay the cost the
measurement exists to decide about.

### 1.3 Ryan plugged the cable into the SWITCH, and the segment was measured after

Verbatim: "the lan cable is plugged into the switch, not unplugging any gx10
box". Measured after:

| reading | after the cable |
|---|---|
| `enP7s7` address / method / gateway / `never-default` | unchanged |
| `enP7s7` routes | one link route, metric 100 |
| default route | still Wi-Fi alone |
| Pi `192.168.88.2`, lladdr `9c:69:d3:4c:cc:c1` | REACHABLE |
| `GET 192.168.88.2:8765/status` | **HTTP 200 in 15.6 ms** |
| distinct lladdrs on the segment after a broadcast ARP | **exactly two** |
| `192.168.88.4` - `.12` | nine entries, all FAILED |

DHCP, in the 40 minutes after the cable: **0** NetworkManager lines, 0
mentioning dhcp, 0 mentioning `enP7s7`; **0** `enP7s7` lines in the kernel
ring. **Controls, because a zero from an unreadable journal looks identical to
a zero from a quiet wire:** 7,372 NM lines all-time, of which 977 mention
`enP7s7` and 1,087 mention dhcp, and 1,635 kernel lines this boot. The readers
work on this box with these filters, so those four zeros are real zeros and
not a broken instrument.

**One reading that would have been wrong from the address alone.** The one
`10.0.0.0/24` neighbour, `10.0.0.45 STALE`, carries lladdr
`30:c5:99:3f:02:ff` -- **the same MAC as `192.168.88.3`**. That is gx10-2,
holding its old wired address and its RYAN-DECISIONS-55 address on one port,
cached from before the move. Read from the address alone, "a `10.0.0.0/24`
neighbour on the isolated segment" says the house LAN has bridged in; read
with the MAC, it is the peer box we put there ourselves. The address was the
wrong discriminator and the lladdr was the right one.

### 1.4 The one real cost, and it is not tidiness

192.168.88.0/24 was a standalone switch with no router, and that ABSENCE OF A
PATH is what made the Pi's unauthenticated daemon on `:8000` acceptable --
every `/api/` route including `stop-current-app` and `start-app`, plus
`:8765`. An uplink is that path. Nothing has arrived and nothing on the
segment moved, but the cable should come out when convenient, for that reason
and no other. All three devices on the segment are static with
`never-default`, so none of them will take a house DHCP lease even if a
server is now reachable; the exposure is inbound, not routing.

---

## 2. Stage 1: the download

- Checkpoint `nvidia/Qwen3.8-Flash-Next-FP4-Local`, revision **pinned to
  `b9ce18a6887e18c089fdea8509a33e63429a3300`**, not `main`. A branch name is
  not a version, and stage 5's model lock has to name something that cannot
  move under it.
- **The worker count was chosen for the DISK, not for the link.** From the HF
  API listing alone (no download): 33 files, 95.2 GiB, 21 shards, largest
  shard **4.66 GiB**. 8 workers therefore hold at most 37.3 GiB of partials,
  so peak is 95.2 + 37.3 = **~132.5 GiB against 399 GiB free**, about 3x
  headroom. **8 `.incomplete` files were observed throughout**, which makes
  the predicted working set a confirmed figure rather than an assumed one.
- Detached as a transient `--user` SERVICE: `systemd-run --unit=qad-download
  --collect`, absolute paths, explicit `WorkingDirectory`,
  `RuntimeMaxSec=7200`. **Detachment was asserted by CGROUP**, never by parent
  pid: `0::/user.slice/.../qad-download.service` against the shell's
  `...app-org.gnome.Terminal.slice/vte-spawn-...scope`. Deliberately NOT a
  harness background task -- this download IS page-cache growth, which is
  exactly what trips the harness reaper, so the one thing it must not depend
  on is the harness's view of free memory.
- The wrapper writes a **terminal line on every exit path** (`DONE rc=0` or
  `FAILED rc=N`), because a killed run and a finished one are otherwise
  identical afterwards and only one of them is a result. The scheduled read
  (120 s polls, a 150-minute ceiling, output captured to a file and never
  `/dev/null`) prints `LOST MEASUREMENT` when the unit is gone with no such
  line.
- The first log lines were read before the download was called started.
  `systemd-run` exiting 0 says the unit was accepted, not that the transfer
  began.

**`DONE rc=0` at 2026-10-15T22:52:27.291Z, elapsed 11 min 1 s**
(`START` 22:41:26.420Z). Reconciled four ways rather than trusted once:

| quantity | predicted | measured |
|---|---|---|
| files | 33 | 33 of 33 |
| bytes on disk | 95.2 GiB | 102,262,310,289 B = **95.24 GiB** |
| `du` of the HF cache | +95.2 GiB | 98.75 -> 194.07 GiB, **delta 95.31 GiB** |
| `df` available | -95 GiB | 399G -> 303G |
| `.incomplete` left | 0 | **0** |

Rates 143-190 MB/s (orchestrator-measured, from the scheduled read's polls;
see the defect in section 7). Path:
`~/.cache/huggingface/hub/models--nvidia--Qwen3.8-Flash-Next-FP4-Local/snapshots/b9ce18a6.../`.

**Nothing was installed into the live venv and no `uv run` was taken in the
live tree.** The downloader is its own venv at `~/bench-archive/194/dlvenv`.
The four `.pth` sha256 prefixes were unchanged throughout: `ecf7a632328ca39b`
body, `74a52cf07e20ad19` brain, `30109e33ee9b1501` mind, `52d413a589a5e3b7`
perception.

---

## 3. The page-cache question, measured -- the premise is DATED, and that is why this ran with the engine up

CLAUDE.md's rule says a bulk write to this NVMe evicts the engine's n-gram
table and so belongs inside an announced outage. **The rule's own text dates
its premise:** the engine that has been serving since 2026-09-26 mmaps no
n-gram table, and held **3.5 MB of 98.57 GiB** resident by `mincore`. Brief
194 puts the `mincore` re-dating in stage 2, so stage 1 ran with Tier A up and
kept the host-memory record instead.

**55 samples at 10 s**, `~/bench-archive/194/memwatch.log`. The sampler was
**armed MID-WRITE** -- first sample 22:43:54.620Z against a 22:41:26.420Z
start, so it missed 2 min 28 s of a 11 min 1 s write -- and
`~/bench-archive/194/memwatch.sh`'s own header comment says so ("ARMED
MID-DOWNLOAD (the download started 22:41:26Z); the first sample's stamp says
how much of the write it missed, rather than pretending to cover it") rather
than letting the record imply full coverage.

| /proc/meminfo | first | min | max | last |
|---|---|---|---|---|
| MemAvailable kB | 22,755,352 | 14,461,932 | 26,563,360 | 26,531,844 |
| Buffers kB | 52,144 | 52,144 | 182,424 | 86,216 |
| Cached kB | 4,547,008 | 4,541,120 | 7,591,216 | 5,927,360 |

`pressure_some_avg10`: first 0.00, **max 4.72**, and brief -- 33 of the 53
samples that carry a pressure reading are 0.00.

**`Cached` ROSE rather than fell**, which is what the dated premise predicts
and the opposite of what the rule warns about: the quantity the rule says to
watch is buff/cache FALLING, and across the window it did not fall. **Tier A
answered `/v1/models` 200 at 22:42Z mid-write and 200 after.**

**This does NOT re-date the rule.** A served 200 and a rising `Cached` say the
write did no harm on this occasion; they say nothing about whether the engine
holds a table that could have been evicted. Only a `mincore` read of the
engine's resident set, before and after a bulk write, re-dates the rule, and
that read is stage 2's.

---

## 4. Checklist item 1: the layout, read before any boot

The useful finding is that the new checkpoint is in the **same family** as the
live one -- same `model_type`, same quant method, same algo, same KV
behaviour -- so the differences are all in the metadata's shape rather than in
what the engine has to do.

`config.json`:

| field | new (QAD) | live | |
|---|---|---|---|
| `model_type` | `qwen4_exp` | `qwen4_exp` | same |
| `quant_method` | `modelopt` | `modelopt` | same |
| `quant_algo` | `MIXED_PRECISION` | `MIXED_PRECISION` | same |
| `kv_cache_quant_algo` | `None` | `None` | same |
| `architectures` | 1 entry (`Qwen4ExpForConditionalGeneration`) | 2+ entries | differs |
| `dtype` | absent | `bfloat16` | differs |
| `config_groups` | absent | dict of 6 | differs |
| `ignore` | 10 entries | 0 | differs |
| `producer` | absent | present | differs |
| `quantized_layers` | 545 | 544 | differs |

**`kv_cache_quant_algo` is `None` on BOTH**, which settles something about
stage 3's argv: the card's `--kv-cache-dtype fp8` is a SERVE-TIME flag that
the checkpoint does not pin. It therefore belongs in stage 3's argv diff as a
deviation we CHOOSE, with its own reason, not as one we inherit from the
weights.

`model.safetensors.index.json`: **375,487 tensors over 21 shard files.**

| top-level prefix | tensors |
|---|---|
| `model` | 370,849 |
| `mtp` | **4,637** |
| `lm_head` | 1 |

- **The MTP weights ship inside the checkpoint.** That is why stage 3's
  MTP-on question is a measurement (invariant 2's withheld-block question
  against the first warm's `cached_tokens`) and not a flag to set and forget.
- **The PLE table is a named tensor group inside the regular shards, not
  separate files**: 266 tensors, e.g.
  `model.language_model.layers.1.ple.conv1d.weight`,
  `model.language_model.layers.1.ple.key_proj.weight`. Nothing to place, and
  no separate file to go missing.
- **298,663 scale tensors** (`...weight_scale`). That is the scale-factor
  format upstream vLLM cannot read, and it is the whole reason the b12x
  container is required rather than preferred.

**Whether the b12x loader ACCEPTS this layout is not established by reading
it.** Nothing in this section claims it does. Counting tensors says what is
in the file; only a load says what the loader will do with it, and that is
stage 2/3's question.

---

## 5. Checklist item 2: tokenizer and chat template -- the headline

**The tokenizer is byte-identical to the live checkpoint's, so the seal and
every token count carry over unchanged.** The prefix alignment work is not
re-opened, `BRAIN_PREFIX_BLOCK` arithmetic does not move, and `/tokenize`
parity is not in question from the tokenizer's side.

Hashed against the live checkpoint's snapshot
(`models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd/`),
sha256 first 16:

| file | sha256[0:16] | |
|---|---|---|
| `tokenizer.json` | `0997f410c57a1f4e` | SAME |
| `tokenizer_config.json` | `b11349aafa7cdc6a` | SAME |
| `vocab.json` | `ce99b4cb2983d118` | SAME |
| `merges.txt` | `a9d356d7bdf1ef49` | SAME |
| `chat_template.jinja` | `c3cf9e34abf4f9e3` | SAME |
| `generation_config.json` | -- | differs as BYTES, **identical in VALUES** |

### 5.1 A correction against this session's own first reading

The orchestrator first reported `generation_config.json` as DIFFERS, from the
hash alone. That was wrong in the way that matters: **the difference is
FORMAT.** The live file is transformers 5.12.1's fully-expanded dump, about
seventy fields at `None`; the new one is the compact form. Every value that
decides anything is identical:

| field | both |
|---|---|
| `do_sample` | `True` |
| `temperature` | `1.0` |
| `top_k` | `20` |
| `top_p` | `0.95` |
| `pad_token_id` / `bos_token_id` | `248044` |
| `eos_token_id` | `[248046, 248044]` |

A hash difference is a question, not an answer. Published bare it would have
sent the next reader hunting a sampling change that does not exist -- and
worse, it would have sat next to five SAMEs, where it reads as the one real
difference in the set.

---

## 6. Two consequences of the download, named here rather than explained after the next receipt

### 6.1 The tokenizer glob now matches 2 on this box where it matched 1

Task 160 Part B is why that costs nothing.
`tests/rules/test_align_head_candidate.py:43` (read 2026-10-15 22:5xZ)
parametrizes over `dt.DECLARED` with the glob kept as DISCOVERY, so the
collected count is `len(dt.DECLARED)` = **4 on both boxes** and the difference
lands in named skip lines instead of in the collected count. The population
line this box now prints, via `tests/conftest.py:796` (read 2026-10-15
22:5xZ):

    tokenizers: 4 declared, 1 resolved, 3 skipped by name on this box
    (Qwen/Qwen3.5-4B, unsloth/Qwen3.6-35B-A3B-NVFP4, unsloth/Qwen3.8-27B-NVFP4);
    1 undeclared present: models--nvidia--Qwen3.8-Flash-Next-FP4-Local

`test_AN_UNDECLARED_QWEN_TOKENIZER_IS_REPORTED_AND_DOES_NOT_RED_THE_GATE`
passes, and its `if extra:` branch -- dormant on this box until 22:52Z tonight
-- **executed in production for the first time**, on the arm gx10-2 built for
exactly this arrival. An instrument never seen to fire has now fired, which is
worth recording in its own right.

### 6.2 One test docstring is stale by this session's hand

`test_AN_UNDECLARED_REPO_ON_A_TMP_HUB_IS_FOUND_AND_NAMED`
(`tests/rules/test_align_head_candidate.py:169`, read 2026-10-15 22:5xZ)
states: "Nothing undeclared is present on this box today (the two Qwen TTS
repos ship no `tokenizer.json` at all), so the branch would otherwise be an
untested one". Something undeclared IS present on this box as of 22:52Z. The
test still passes -- it runs against a tmp hub, not the real one -- but its
premise about the real box is now false.

Routed to the planning session, not edited here, because it is gx10-2's prose.
Either the new repo joins `DECLARED` with its reason (it is about to become
the live engine, which is the strongest reason in the set), or that sentence
takes a dated correction.

---

## 7. Two defects in this session's own instruments

1. **A sampler whose first sample is garbage by construction.** The scheduled
   read's first poll printed `rate=880MB/s`. That is not a link reading: the
   previous-bytes counter was initialised at 0, so the first delta was the
   whole pre-existing 103 GiB cache over one interval. Real rates begin at
   poll 2, and the 143-190 MB/s band in section 2 excludes poll 1.
2. **The memory record's pressure column is `NA` for its last two samples**,
   by construction and not by failure: `memwatch.sh`'s tail loop (the two
   samples taken after the unit goes inactive) hardcodes `NA` in the pressure
   field rather than re-reading `/proc/pressure/memory`. So the pressure
   figures in section 3 are over 53 of 55 samples, and the two missing are the
   post-write tail, which is the least interesting part of the window. Stated
   because a column that is sometimes `NA` for a real reason and sometimes
   `NA` for a broken reader is the same two characters.

---

## 8. What stage 1 does not establish

- That the b12x loader reads this layout (section 4).
- That the n-gram rule can be re-dated (section 3; that is a `mincore` read,
  stage 2's).
- Anything about latency, tool-call parsing, the thinking flag, or coherence.
  No model was loaded and no request was served from this checkpoint.

---

## 9. Raw artefacts

Under `~/bench-archive/194/` (sha256, measured here 22:5xZ):

| file | lines | sha256 |
|---|---|---|
| `download.log` | 13 | `80b66033489ffa7cfc3923bf7a83233e3546a35fb19232acc118f6ff002ab73b` |
| `memwatch.log` | 57 (1 header + 55 samples + 1 note) | `c72795ee76783535ac09ce580759a7424e9a02bf27c59bfb50f0559006727551` |
| `download.sh` | -- | `3ae6ff709d1c9ab95e4fcf39ab4844e51394b9205a6f28a6438c1e3b7a1a0f92` |
| `memwatch.sh` | -- | `4baa9dc4a9de1372a438908c4fc8fd5a70c2b16658cb0b968803260826450e08` |

**Nothing over 5 MB went under `bench/`.** In fact nothing at all did:
`bench/194/` does not exist as of 2026-10-15 22:5xZ, because every stage-1
artefact is a small record that belongs with the 1 Hz records rather than a
copy of one. Brief 194 names `bench/194/` as the place for raw; if a later
stage produces something that belongs in the tree, it starts the directory.

---

## Stage 2, the image

**Not taken yet.** No pull of `eugr/spark-vllm-b12x`, no digest pinned, no
`mincore` read of the live engine's resident set.

## Stage 3, the stand-in

**Not taken yet.** No outage announced, no Tier A stop, no second-port serve,
no argv diff.

## Stage 4, the bench against the live engine

**Not taken yet.** No interleaved TTFT or decode figures, no tool-call parse
run, no read by Ryan.

## Stage 5, the cutover

**Not taken yet.** Tier A is unchanged and still serving the live checkpoint;
no image baseline moved, no container renamed, no knob re-resolved.
