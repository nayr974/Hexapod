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
  stage 2's). **SETTLED 2026-10-16T02:35:03Z, and against the premise rather
  than for it: section S2.1.**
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

Taken 2026-10-16 (gx10-1, `f744cb97`); the stage's full narrative -- the digest
pin, the nine dropped patched-module binds, the five rulings for stage 3 -- is
the handoff entry of 2026-10-16 02:59Z and is not retyped here. **This heading
carries the one reading stage 1 named as owed**: the `mincore` re-dating.

### S2.1 The latency record is RE-DATED at 2026-10-16T02:35:03Z

Section 3 above ran stage 1 with the engine up on a premise it then declined to
re-date on its own evidence ("only a `mincore` read of the engine's resident
set, before and after a bulk write, re-dates the rule, and that read is stage
2's"). **That read is now taken and it goes the other way: the premise was
wrong in both halves.**

| `mincore`, 41 named files | before the pull | after |
|---|---|---|
| resident set | 21.42 GiB (5,614,122 pages) | **9.29 GiB (2,435,261 pages)** |
| the 26.82 GiB PLE packed table | 265,337 pages | **5,310 pages, -98.0%** |

The engine serving since 2026-10-02 **does** mmap a table -- the PLE packed
table, read on the DECODE path under `VLLM_PLE_CPU_OFFLOAD=1` -- and held
5,345,630 of 25,839,731 shard pages at baseline, **not the 884 pages the
dated premise records for task 112's engine**. The denominator matches task
112 file for file: two sessions, one instrument.

**So every Tier A latency figure dated before 2026-10-16T02:35:03Z stands on a
different page-cache state**, and a figure from before the stamp compared with
one from after is not a comparison. That sentence is the entry, and it is
carried in all three places a future reader will land:
`docs/rules/turn-latency-invariants.md`'s baseline section, `CLAUDE.md`'s
n-gram premise note (re-dated in both clauses), and here.

**Two things this does NOT say.** It does not say the pull cost the robot
anything measurable: the engine answered `/v1/models` 200 throughout, in about
1 ms, last at 02:47:25Z. And the reason is not resilience -- **the table was
already 96.2% cold at baseline**, so there was little left on the decode path
to lose, and the 36 shards' 11.13 GiB are load-time reads the swap's own boot
would spend anyway. A served 200 beside a 98.0% eviction is a statement about
how cold the table already was, not about whether a warm one is worth holding.
There was no self-re-warm either: +104 pages in 4.5 minutes.

**The standing clause is unchanged and is the point of re-dating rather than
deleting**: at each engine swap the resident set is read with `mincore` and the
notes re-dated, and a write's outage is decided by that reading and not by the
rule's old figure.

## Stage 3, the stand-in

**No stand-in has SERVED.** Three attempts and the spec rebuilt from the card's
own serve line are in the handoff entries of 2026-10-16 02:59Z and 04:08Z and
in `bench/194/stage3/`; the stage is HELD with no outage, on RYAN-DECISIONS 82
(the selected PLE mode needs io_uring and `docker-default` AppArmor refuses
it). **The one entry this heading owes now is the tripwire consequence of the
GMU derivation, and it is recorded here precisely because it was NOT applied.**

**SUPERSEDED AT 2026-10-16T10:50:34.406864934Z, AND THE PARAGRAPH ABOVE IS
KEPT BECAUSE IT IS THE RULING ATTEMPT 3 WAS BUILT UNDER.** A stand-in HAS
served. The third attempt served at that stamp, generated, and was taken down
about a minute later. RYAN-DECISIONS 82 was not worked around to get there:
the seccomp half is Ryan's own HOST-WIDE grant and the AppArmor half is still
enforcing, so this container ran strictly tighter than the vendor's own run
block (S3.3). Nothing above is edited: "No stand-in has SERVED" was true of
the record for the **32 min 0.4 s** between its commit (`3f9edb8f`,
2026-10-16T10:18:34Z, MEASURED HERE) and the serve line, and the HELD ruling
is exactly why
attempt 3 was rebuilt from the model card rather than diffed from the live
engine's argv, which is the change that made it work.

**No audit row moved by this stage either**, for the header's reason
unchanged: a stand-in that serves is not a behaviour read. Only stage 4's
read -- Ryan's judgement and the frozen suite -- can move a row.

### S3.1 The derived GMU is 0.676 and `GMU_BASELINES` is deliberately NOT edited

The stand-in's `--gpu-memory-utilization` was derived from measured terms
rather than taken from the card's 0.975 (the card's box has no brain beside
it). The arithmetic and every term's provenance are in
`bench/194/stage3/standin_create_c.sh:82-145`: `(W + N + A + G + K) / D` with
W 68.302 GiB measured, N a **range** 3.12-3.59 GiB measured twice on the same
image and binary with the LARGER taken (an over-estimate lands in a smaller KV
cache, one visible log line; an under-estimate lands in an OOM during
inference), A 1.92, G 0.03, K 8.39 held equal to the live engine so the
comparison is like for like. **0.67625 -> 0.676**, with the lower N giving
0.672, so the non-torch range maps the GMU to [0.672, 0.676].

`deploy/model-performance-d9d10/live_plan.py`'s `GMU_BASELINES` (`:98-108`) is
a dated table that **refuses anything not in it**
(`need(gmu in GMU_BASELINES.values(), 'unreviewed --gpu-memory-utilization
baseline')`, `:183`), and 0.676 is not in it, so that tooling refuses the
stand-in's value -- **correctly**. The script's own header says so and says
whose the repair is ("Adding a dated baseline is Ryan's, in the same push").

**A dated entry was NOT added, and the reason is that it would move a tripwire
rather than record a review.** Three mechanical consequences, read off the
source rather than assumed:

1. **The module-level table is the d9d10 SPEC's table** (`_D9D10` takes
   `gmu_baselines=GMU_BASELINES`, `:301`). Adding a key to it widens the live
   engine's reviewed set with a number derived for a different image.
2. **`Spec.gmu_reviewed` is `self.gmu_baselines[max(self.gmu_baselines)]`**
   (`:92-95`) -- the NEWEST dated entry. A `'2026-10-16'` key would silently
   make **0.676 the live engine's reviewed value**, which is the opposite of
   what a dated table is for.
3. `proposed_args` would then ACCEPT 0.676 against the serving engine, and the
   tool's own comment says the repair for a refusal is "to move the reviewed
   value in the SAME push as the argv ... never to loosen the check" (`:172-182`).

And the condition the table exists to encode is not met: **194's stand-in has
not qualified.** 196 already built the right home for this -- each spec carries
its own `GMU_BASELINES`, and the b12x spec is `pending` by name
(`live_plan.py:313-321`), refused by `spec_for` until "a stand-in that has
served, never from a guess". So the entry belongs in the b12x spec's own table,
in the push that follows the first boot that serves, and it is Ryan's to make
with the argv. **Recorded rather than done** -- which is the same ruling stage
2 took for the perception `row_keys` declarations in results 195 section 2.

**One figure to carry forward with its provenance, because two are in the
record:** the derivation printed **0.672** at 04:08Z (the handoff entry's
"GMU 0.672, not 0.700") and **0.676** in the rebuilt spec at
`standin_create_c.sh:145`. They are the two ends of the same measured N range,
not a correction of one by the other, and 0.676 is the one the script would
boot with because it is the conservative end.

**Provenance for S3.2 through S3.8.** Every figure about the container, the
boot and the window was measured on gx10-1 by the orchestrating session
inside and around [10:40:07.842Z, 11:00:31.036Z] and relayed to this writer.
Everything marked MEASURED HERE was taken by this session at 2026-10-16
12:1x-12:2xZ, read-only: the store through
`sqlite3.connect("file:.../hexapod.db?mode=ro", uri=True)`, the tree and its
history through `git`, and one saved log file from attempt 2. **No container
was created, started, stopped or inspected by this writer**, and 194c's own
log is not in the tree, so the boot's lines below are relayed except where
attempt 2's saved log carries the same string. S3.8 lists what could not be
reconciled, and says so rather than tidying it.

### S3.2 THE FINDING: the attention block size is 2960 and it is FORCED, not a setting

The engine said it itself, `interface.py:1051`:

> Setting attention block size to 2960 tokens to ensure that attention page
> size is >= mamba page size.

**Our live Tier A runs 1600** (`deploy/brain.env.example:219`
`BRAIN_PREFIX_BLOCK=1600`, which `docs/rules/turn-latency-invariants.md:55`
requires to be "the number the engine prints at start" -- MEASURED HERE, both
citations re-read). This stack withholds one whole block from every prefix:
boots 6 and 7 of 2026-09-21 measured it on the wire (an identical prompt two
minutes apart still recomputed a full block, 28,673 = 9 x 3,184 + 17 with
nine blocks held, so the floor is `block_size / prefill_rate` on every turn),
and `docs/results/172-the-social-bid-cold-prefix.md:392` states the same thing
from the other end, "one whole block withheld from every prefix".

**So the swap moves the withheld block from 1600 to 2960: +1360 tokens on
every prefix, 1.85x, structural, with no flag to turn it down**, because the
number is DERIVED from the mamba page size rather than chosen.

**And `--block-size 16` is not the lever on it.** It is set at
`bench/194/stage3/standin_create_c.sh:479` and enters the derivation only
through `KA = lcm(min(backend kernel block sizes), block_size)` (`:650`,
itself quoting `interface.py:1040-1047`, code that is not in this tree), which
fixes the GRANULARITY of the forced number and not its magnitude: by that
formula `KA` cancels, leaving `attn_block ~= mamba_page / A =
3,207,168 / ~1,087.5 ~= 2,950` tokens, rounded up to the next multiple of
`KA`. DERIVED HERE, and it is the arithmetic that matters for the decision:
**lowering `--block-size` cannot bring 2960 down toward 1600** -- only a
smaller mamba page could, and `--mamba-ssm-cache-dtype float32` nearly
doubled it on purpose (1,634,304 -> 3,207,168 B, 1.96x; S3.2a).

**This is the number the engine-swap decision turns on. Stage 4's job is now
to PRICE it against an interleaved control, not to discover it.**

**A TTFT WAS DELIBERATELY NOT TAKEN INSIDE THIS WINDOW.** One latency figure
off a stand-in with no interleaved control is the delta-without-its-base-arm
fault, and it would have been read as evidence for or against the swap by
whoever found it first; worse, S2.1 re-dated every Tier A figure taken before
2026-10-16T02:35:03Z onto a different page-cache state, so the only legitimate
comparison is an interleaved one taken after that stamp. The window produced a
serve line, a generation and this block size, and no latency number at all.
That absence is deliberate and is recorded so nobody fills it in from the
boot log later.

#### S3.2a The prediction was written before the boot, and one of its own falsifiers fired

`standin_create_c.sh:665-677` predicted this number before anything was
stopped: **2912 to 2976 tokens, a multiple of 32**, for an fp32 ssm state
(mamba page 3,207,168 B), with a PASS arm and three named falsifiers: 1504
would mean `--mamba-ssm-cache-dtype float32` never took effect ("STOP and
re-read, do not retry"), 1600 that something was reading the old image's
geometry, and
**"anything that is not a multiple of 32 -> KA is not 32 and the inversion of
A above is void; re-derive before trusting the GMU's A"**.

**2960 is inside the numeric band and is NOT a multiple of 32.** 2960 / 32 =
92.5; 2960 = 16 x 185. DERIVED HERE, arithmetic only: the KA = 32 model cannot
produce 2960 at all, so that assumption is refuted rather than merely
unconfirmed, and at KA = 16 the formula as the script quotes it puts the
per-token attention page at 3,207,168/185 <= 16A < 3,207,168/184, i.e.
A in [1083.50, 1089.39) B. Attempt 2's 1504 under the same KA = 16 gives
1504/16 = 94 and A in [1086.64, 1098.32) B; the two intersect at
**[1086.64, 1089.39) B/token**, which is why the KA = 32 band contained the
right answer anyway. Both arms of that prediction have to be reported, not
just the one that passed.

**The falsifier's instruction is itself misdirected, and S3.1's GMU stands.**
"Re-derive before trusting the GMU's A" spells one letter for two different
quantities: the block-size formula's `A` is per-token attention page BYTES
(inverted, now void at KA = 32), while the GMU's `A` is 1.92 GiB of peak
activation **measured live** (`standin_create_c.sh:110-113`, with its own
stated assumption that max-num-seqs 4 / max-num-batched-tokens 2048 /
max-model-len 262144 are held equal). The GMU never consumed the inversion, so
KA being 16 does not move 0.676 by anything. A name two components both spell
will be spelled two ways -- here inside one comment block, by one author, in
one file.

### S3.3 The attempt, and three of my own first reads of it were WRONG

Container `qwen38-standin-194c`, id `a8169b83001c`, created from
`bench/194/stage3/standin_create_c.sh` **while the live engine was still
serving**: `docker create` binds nothing, so the create cost zero outage and
every precondition below was asserted against the real created object before
anything was stopped. The script's own guards passed and are quoted because
they are the thing that refused attempts 1 and 2's shape: `Cmd tokens: 58
(expected 58) -- OK`, `docker-level tokens: 64 (expected 64) -- OK`,
`argv in container = 1 Entrypoint + 58 Cmd = 59`. MEASURED HERE: the two
expected constants are `EXPECT_CMD=58` and `EXPECT_ARGS=64` at
`standin_create_c.sh:621-622`, and the three printf lines are `:633-635`, so
the counts were asserted and not merely printed.

**The three wrong reads are the useful part, and all three were corrected
inside the same turn, before the stop.**

1. **The image read as ABSENT and is PRESENT.** `docker images --digests |
   grep b12x` returned NOTHING. `docker inspect
   "eugr/spark-vllm-b12x@sha256:03a956544e9f9b4b7ba91690469fbe7848bdbef29a7d2e0f5788368467bb3595"`
   returns it present: id `sha256:a7f76ae9f18c7701c9cde5f72c606393d9a21ca94dd8e53b27589935f64fcbe2`,
   `RepoTags=[]`, `RepoDigests=[eugr/spark-vllm-b12x@sha256:03a9565...]`, size
   18,186,256,536 B. **An untagged image does not populate the Repository
   column the pattern searched**, so the grep counted a column, not the
   population -- print what the pattern matched. The digest pin was never in
   doubt; `standin_create_c.sh:50` already records `RepoTags -> []` as a
   measured fact, which is the line that would have caught this read.
2. **`.HostConfig.Mounts` read 0 against a spec naming five mounts.** `-v`
   populates `.HostConfig.Binds`, which holds exactly **5**:
   `/home/ryan/.cache/vllm`, `/home/ryan/.cache/flashinfer`,
   `/home/ryan/.triton`, `/home/ryan/.cache/b12x` and
   `/home/ryan/.cache/huggingface`, each to its `/root/...` counterpart.
   Wrong field, not a spec fault -- MEASURED HERE against
   `standin_create_c.sh:195-199`, which builds exactly those five `-v` pairs.
3. **`SecurityOpt` read `[label=disable]` with no seccomp flag, and seccomp
   was the entire io_uring blocker.** It is not missing: it is Ryan's
   HOST-WIDE grant. MEASURED HERE -- `/etc/docker/daemon.json` holds exactly
   one key, `{"seccomp-profile": "unconfined"}` -- and `docker info` reports
   security options `["name=apparmor", "name=seccomp,profile=unconfined",
   "name=cgroupns"]`. **AppArmor is still present and enforcing.** So this
   container runs strictly tighter than the vendor's own run block, which
   drops both (`standin_create_c.sh:163-174` declines both `--security-opt`
   tokens and says why for each). That is RYAN-DECISIONS 82 satisfied, not
   waived.

The rest of the created object, read off the same inspect: `NetworkMode=host`
-- which is why `PortBindings` is empty, and the reason the serve line binds
`127.0.0.1` rather than `0.0.0.0` (`:362-369`) -- `ShmSize=17179869184`
(the `--shm-size=16g` of `:158`) and `Memory=0`.

**The four tokens that killed attempts 1 and 2, read back off the created
`Config.Cmd` rather than off the script:** `--mamba-ssm-cache-dtype float32`,
`--linear-backend b12x`, `--moe-backend b12x`, `--gdn-decode-kernel b12x`,
plus `--load-format b12x`, `--gpu-memory-utilization 0.676`,
`--mamba-cache-mode align`, `--tool-call-parser qwen3_xml`,
`--quantization modelopt_mixed`, `--port 18300`, `--host 127.0.0.1`.
**`--enable-log-requests` ABSENT, asserted False**, so this container's log
cannot carry request bodies and is safe to grep -- which is also why the
boot's figures below exist at all. MEASURED HERE: every one of those tokens is
built at `standin_create_c.sh:368-595` and the drop of
`--enable-log-requests` is ruled with its cost at `:597-603`.

### S3.4 The guard was armed BEFORE the stop, and the drives found two of its faults

The 62-hour lesson of 2026-10-10 is that a guard living inside the thing it
guards dies with the session between the stop and the gates.
`/home/ryan/bench-archive/tier-a-restore.sh` was therefore armed as a
transient unit before anything was stopped: `systemd-run --user
--on-active=35min --unit=hexapod-tier-a-restore-194c
--timer-property=AccuracySec=1s`, **verified listed** (`fires Fri 2026-10-16
11:14:09 UTC`), with an explicit refusal path if the timer did not appear.

It extends `window_receipt.sh`'s form rather than reusing it, for a reason the
window would have exposed: that guard runs `docker start qwen38-flash` alone,
which **fails EADDRINUSE against a stand-in still holding 127.0.0.1:18300**,
so this one stops every `qwen38-standin-*` first (MEASURED HERE: the header at
`tier-a-restore.sh:8-12` and the stop loop at `:17-24`).

**It was drive-tested twice as a no-op before it was trusted, and the drives
found two faults of my own:**

* it derived elapsed seconds from the loop counter, printing `200 after ~6s`
  for an answer that took 20 ms;
* its stand-in loop printed nothing on an empty list, which reads identically
  to a loop that never ran -- a blind instrument, and the one shape this
  session keeps producing.

After the fixes its log reads `stand-ins found: 1 [qwen38-standin-194c]` and
`200 after 536s (measured, not derived from the loop counter)`. MEASURED HERE:
the fixed script computes both from `date +%s` against `T0` (`:15`, `:34`,
`:36`, `:39`) and prints the found count with its names always (`:18`), and the
parenthetical is in the source string, not in the prose about it.

### S3.5 THE WINDOW: 20 min 23.2 s, and the serve line read by STAMP, never by a count

| stamp (UTC, 2026-10-16) | event |
|---|---|
| 10:40:07.842 | Tier A `qwen38-flash` stopped -- `STOP_TS` |
| 10:40:09.444 | stand-in `qwen38-standin-194c` started -- 1.602 s changeover |
| 10:50:34.406864934 | **stand-in SERVE LINE**, `/v1/models` 200 |
| 10:51:39.036 | Tier A `docker start`, by the guard's own script |
| 11:00:31.036156589 | **Tier A's fresh serve line**, `200 after 536s` |

**Tier A unavailable 10:40:07.842Z -> 11:00:31.036Z = 1,223.194 s, 20 min
23.194 s** (DERIVED HERE from the two stamps). The stand-in therefore held
18300 with a serving engine for about a minute of that, between its own serve
line and the restore.

**The serve line is read BY TIMESTAMP against the container's `StartedAt`
(10:51:38.803Z), never by counting matches**: Tier A's log holds **32**
`Application startup complete` lines, one for every start that container has
ever had, so any instrument that greps for the string and treats a hit as
"up" reads up on a stale one. The three stamps above that carry nanoseconds
are `docker logs --timestamps` output, which is the only form that can be
compared with `StartedAt` at all.

**IT SERVED AND IT GENERATES, which a 200 does not establish.** Served model
id `qwen3.8-flash-next`. A real completion with room to answer
(`max_tokens=256`, `enable_thinking: false`) returned `finish_reason=stop`,
content `'ready'` (5 characters), `usage prompt=19 completion=2`. A route
answering 200 is not a working engine; a finish reason of `stop` with a
non-empty body on a 256-token budget is.

**Boot phases, off the engine's own log.**

| stamp | line | figure |
|---|---|---|
| 10:40:35.274 | `model_runner.py:424` | loading model from scratch |
| 10:42:35.370 | `default_loader.py:575` | b12x weights, **116.86 s** |
| to 10:49:53.049 | b12x `sequence.gdn_prefill` | **JIT, `0 cached` -- THE LONG POLE** |
| 10:49:53.049 -> 10:50:18.216 | `kernel_warmup.py:174`/`:187` | JIT warmup, **25.167 s** |
| same phase | `kernel_warmup.py:252` | FlashInfer autotune SKIPPED, disabled |
| 10:50:30.195 | `entry.py:139` | server on 127.0.0.1:18300 |
| 10:50:34.406 | startup complete | the serve line |

The weights line reads **71.74 GB selected on rank 0, 72.71 GB physical
reads** in 116.86 s. The JIT phase is b12x compiling `sequence.gdn_prefill`
from nothing: its progress lines read e.g. `8/64 ready, candidates 204/256
prepared, 1180 measured, 0 cached, 2350 compilations`. DERIVED HERE: the
weight-load line to the warmup start is 437.679 s, 7 min 17.7 s, which is the
outside bound on the "~6.5 min" of JIT reported for it, and the server line to
the serve line is 4.211 s.

**The JIT is the long pole and the premise that it will shrink is NOT yet
tested.** `standin_create_c.sh:191-194` states the `/root/.cache/b12x` bind is
"already warm from attempts 1 and 2 -- that work is not lost"; the boot read
`0 cached` with 2,350 compilations, because attempts 1 and 2 both died before
reaching `sequence.gdn_prefill`. So the cache is warm NOW, for the first time,
and whether a second boot is ~6.5 minutes shorter is a prediction, not a
finding. MEASURED HERE, and not a controlled comparison because the spec
differs: attempt 2's own `default_loader.py:575` reads `Loading weights took
495.42 seconds` (`~/bench-archive/194/standin-boot-b.log`, 10-16 05:46:22)
against this boot's 116.86 s, 4.24x.

**Supporting figures, same log.** `kv_cache_utils.py:2850`: GPU KV cache
**596,603 tokens**, maximum concurrency **2.28x** for 262,144 tokens per
request -- DERIVED HERE, 596,603 / 262,144 = 2.2758, so those two figures are
each other's check and both come from one number.
`kv_cache_utils.py:753`: `kv lcm block sizes 2960`, the same number as S3.2
from the allocator's side rather than the platform's. `gpu_worker.py:854`:
GMU `0.6760` is equivalent to `0.6758` without CUDA-graph memory profiling,
and 0.6762 would hold the same effective KV cache -- **so the engine's own
arithmetic confirms S3.1's derived 0.676**, and says the last digit of that
derivation is below the engine's resolution. The 0.672-to-0.676 spread S3.1
carries is NOT below it: 0.004 of D = 121.63 GiB is 0.487 GiB, twenty times
the 0.024 GiB the engine calls equivalent. Taking the conservative end cost
nothing measurable and the range was still worth printing.

### S3.6 THE WINDOW'S COST, with its queries -- and two of the three zeros are not readings

All counts below are over the half-open window
**[`2026-10-16T10:40:07.842`, `2026-10-16T11:00:31.036`)**, MEASURED HERE
against `hexapod.db?mode=ro`. **The bounds are written WITHOUT a trailing
`Z` on purpose**: every stamp in the store carries one, and
`'...31.036' < '...31.036Z'` lexically, so the upper bound excludes a row
written exactly at the serve stamp while the lower bound includes one written
exactly at the stop stamp -- half-open, stated, rather than a boundary second
counted twice or not at all.

**HIS turns: 0.** `SELECT COUNT(*) FROM turns WHERE role='user' AND source IN
('voice','web') AND ts>=? AND ts<?`; non-zero control all-time **4,070**.
**AND THE 0 IS A PRECONDITION READING, NOT A COST READING**: MEASURED HERE,
`turns`' most recent row of any kind is `2026-10-16T07:39:07.705Z` and his
most recent `voice`/`web` turn is `2026-10-16T03:10:04.567Z`, **7 h 30 m
before the window opened**. What the 0 establishes is that nobody was waiting
on the engine; it establishes nothing about the outage, and an all-time
control proves the query runs, not that the table was live during the window.

**ERROR runs: 0**, non-zero control all-time **190** -- and this zero is
worse. MEASURED HERE: `runs`' most recent row of ANY state is
`2026-10-16T07:39:07.707Z`, and the table has taken **0 rows of any state
since the brain restarted at 09:51:41.731Z**. The window sits three hours
past the last row the table ever received. **193 step 7's exact predicate**
(`SELECT COUNT(*) FROM runs WHERE state='ERROR' AND gate='gates:not-voice'
AND ts>=? AND ts<?`) reads **0** here too, over an all-time control of **126**
(`session_id` `reachy` 78, `reachy-iv` 48). A cost line built on `runs` would
have reported this window clean, and it was not.

**Not claimed: that the `runs` writer is broken.** MEASURED HERE, `turns` and
`runs` stop at the same instant -- `07:39:07.705Z` and `07:39:07.707Z`, 2 ms
apart -- which is exactly what no conversational run since 07:39 looks like,
and his last turn was 03:10:04.567Z. Whether anything else should have written
a `runs` row in the nine hours since is a read for whoever owns that table,
not a finding of this window. What IS a finding of this window is that **a
cost line cannot distinguish those two cases from the zero**, and must
therefore print the table's most recent row beside its count.

**THE COST IS THERE AND IT IS IN THE LEDGER.** `source='model_gateway'`,
`json_extract(json,'$.error')` (the rows are double-encoded, so the payload is
parsed twice before the key is read -- read the path at the writer):

| window | rows | with an error | kinds | tiers |
|---|---|---|---|---|
| mirror 20.4 min before | 13 | **0** | -- | a 12, b 1 |
| **inside the window** | 14 | **11** | `TierUnavailable` x11 | a 11, b 3 |
| back, before the restart | 22 | **0** | -- | a 17, b 5 |
| after the restart | 33 | **0** | -- | a 25, b 8 |

**11 `TierUnavailable`, every one on `tier='a'`, with `finish_reason` NULL on
exactly those 11; the other three ran on `tier='b'` and finished `stop`.** Ten
of the fourteen carry `periodic`. Three window-adjacent zeros, not an all-time
control, are what make the 11 a reading. **That is the window's cost: eleven
refused tier-A calls, ten of them periodic warm passes, with the fallback
answering three.**

**`mind.inner_life` rows inside the window: 20 -- and they are NOT passes the
outage ate.** All 20 carry `trigger='briefing'`, `blocked='resting'`, `state`
absent, and **0 of 20 carry a `run_id`**; the mirror 20.4 minutes BEFORE the
window hold **also 20**, identical in every one of those fields. The faculty
was held by `resting` and was not passing at all, so **the outage cost it 0
passes** -- which is a different sentence from "it ran 20 passes and they
failed", and a cost line that counted the rows would have written the second.

**The named refinement, and it is 193 step 7's to carry: the consumer's row
COUNT is not the consumer's cost.** 193 step 7 rules that "the window's cost
line names the faculty passes it eats"; this window says how to read one.
A row that never reached the engine cannot be the engine's cost, and the
in-tree discriminator is the row's key SET, not a null test:

| `mind.inner_life` key set | rows, all-time |
|---|---|
| `at capped effects event trigger used why` | 116 |
| `at blocked effects event trigger why` | **76** |
| `at effects event malformed ms run_id state trigger why` | 68 |
| `at capped effects event for_s ticks trigger why` | 33 |
| `at effects event ms run_id state trigger why` | 12 |

**80 of 305 rows carry the `run_id` key and all 80 are non-null; 0 of the 76
blocked rows carry it.** So a `run_id` present is a sufficient mark that the
row reached the engine -- but its absence is NOT sufficient to mark a block,
because **149 non-blocked rows have no `run_id` either** (the cap and
cap-cleared rows, which also never call). Stated the way a cost line can use
it: count the rows whose key set carries the pass payload (`run_id`, `ms`,
`state`), and classify the rest by the key that names their door (`blocked`,
`capped`).

**And the comparison this was handed to me against does not resolve.** Brief
193 step 7 cites 198 for "all 24 of the inner life's ERROR passes sat inside
four receipt windows, six per window, the whole hourly budget, while the cost
line read '0 of his turns'". What is in the tree is brief 198's own Why: of
the 74 passes the faculty has ever run, FINAL 49, **ERROR 24**, STREAMING 1,
32.4 percent all-time -- and the per-window attribution is brief 198 **step 2,
not yet taken**. `docs/results/198-*.md` does not exist (MEASURED HERE, `ls
docs/results` over 190-206 lists 190-197, 200-202, 205). So "results 198's
four windows, 24 of 24 in-window" is not a citation this file can make. What
this window contributes to 198 step 2 is its own row of that table, measured:
**11 `TierUnavailable` on tier A inside [stop, serve line], 0 in each of the
three adjacent windows**, and they are `model_gateway` ledger rows, not `runs`
rows.

### S3.7 The blocked row's WHOLE LIFE, measured: 76 rows, and the lesson sat one branch away

gx10-2's defect, measured here because the rows are on gx10-1's store and the
outage is what made them worth counting. **197's blocked branch wrote a row
per TICK with no per-episode guard**: at
`8320883c:brain/src/brain/mind_loop/inner_life.py:995`,
`self._row(trigger, now=now, blocked=self.block_kind(blocked))` sits
unconditionally inside `if blocked:`. **Three lines below it, the cap branch
has the guard** (`:998-1006`) and its comment records exactly why
(`:999-1002`, quoted verbatim from that commit's blob):

> ONE ROW PER EPISODE, NOT PER TICK. Live on 2026-10-15 this wrote fifty rows
> in fifty minutes for one refusal, which a census then has to subtract; and
> because the cap counted them, the noise was also the cause. The row is
> written once, at the episode's start, with the count it saw.

and `_cap_cleared` closes that episode with one row saying how long it ran
(`:1015-1034`, whose docstring is `"refused for 54 minutes" is one fact, not
fifty`; the writer both branches call is `:1090`). **The lesson
was written down, dated, one branch away, and not applied to its neighbour.**
MEASURED HERE, and the citation is pinned to 197's commit on purpose: those
line numbers do not resolve in HEAD, because 202 removed the whole path
(HEAD's `inner_life.py:919` and `:1012` mention `_blocked` only in prose).

**Four windows, every row `trigger='briefing'`, `blocked='resting'`,
`source='route'`, `writer='mind.inner_life'`, key union
`['at','blocked','effects','event','trigger','why']`:**

| window | rows |
|---|---|
| mirror 20.4 min before 194c's window (from 10:19:44.648Z) | 20 |
| inside the window, Tier A DOWN | 20 |
| Tier A back, before the 201+202 restart (35.53 min) | 36 |
| after the restart, 11:36:02.609Z to 12:19:44.575Z | **0** |

**`$.blocked` rows ALL-TIME: 76**, every one `mind.inner_life`, every one
`blocked='resting'` and `trigger='briefing'`, 0 with a `run_id`. 20 + 20 + 36
= 76 exactly, so those three windows are not samples of the population --
**they ARE the population**, and the fourth window is its end. That closed
count with its denominator is the whole cost: **76 rows.**

**The rate is one row per 60 s poll and it does not move with the engine.**
First row 10:20:42.219Z, last 11:35:43.184Z: 76 rows, 75 gaps, every measured
gap 60.0 to 60.1 s, span 75 min 0.965 s, mean 60.013 s. Twenty in 20.4 min
with Tier A up, twenty in 20.4 min with Tier A **down**, thirty-six in 35.5
min with Tier A up again. **The rate being identical inside and outside the
outage is what proves it was the poll and not the outage** -- and it is why
S3.6's 20 could not have been passes the window ate.

**The life is TWO spans and the record carries both, because the relayed
single figure was the wrong one.**

* **The writer's deployed life: 1 h 44 m 20.878 s.** `brain_started` at
  `2026-10-16T09:51:41.731Z` (MEASURED HERE: a `gateway` ledger row with
  `$.event='brain_started'` at exactly that stamp, corroborated by commit
  `fcc5343c`'s step line, "the 191+195+197 restart published 09:51:40Z") to
  the 201+202 restart marker at `11:36:02.609Z`.
* **The row sequence's life: 1 h 15 m 0.965 s.** The writer was live for
  **29 min 0.488 s before it wrote its first row**, because the refusal
  episode had not started yet -- `resting` was not yet true.

So "76 rows in its whole life" is exact, and "a row a minute for 1 h 44 m"
would have been wrong by 29 rows that were never written. A floor on a
writer's age is not a floor on what it wrote.

**How it ended, and the general fact in it.** The last blocked row is
11:35:43.184Z; the restart marker is 11:36:02.609Z, **19.425 s later**. The
fix was written and landed over two hours earlier -- `e50f612a`, "the guard
not the door, sixty held ticks leave one row", recorded as already landed in
the handoff entry of 2026-10-16 09:33Z -- and 202
then removed `_blocked` altogether (results 202 `:335`, "Fixed at `e50f612a`
as its own commit ahead", and `:474`). **Neither reached the RUNNING brain
until the restart.** The 76 rows are the span between the commit and the
restart, not between the defect and the fix: a fix in origin is not a fix in
the process, and the only instrument that can tell them apart is a row count
with a restart marker beside it. Brief 206 is where the shape is ruled
(`docs/tasks/206-the-occasion-row-has-a-third-state-and-a-sleeping-night-is-readable.md:36`,
"PER DECLINE EPISODE, the per-episode guard shape (`e50f612a`)"), and 197
section 2 is the writer that wrote them ("It writes one row per blocked firing
now", `docs/results/197-the-inner-lifes-rows-mean-what-they-say.md:46`).
**CITATION CAVEAT:** `e50f612a` does not resolve as an object in this
worktree (`git cat-file -t e50f612a` -> "Not a valid object name"), so it is
cited as results 202 and the handoff cite it, not as a commit this writer
read.

### S3.8 What this record could NOT reconcile, named rather than tidied

This writer held `docker` and the live 194c log outside its permission, so the
boot's own lines are relayed. Said plainly, with what was done instead:

1. **"601 s after start" does not reconcile and the figure to carry is
   624.963 s.** Serve stamp 10:50:34.406864934Z minus `START_TS`
   10:40:09.444Z is **624.963 s**, 10 min 24.963 s. The 601 s is consistent
   with the watcher's own clock rather than the container's:
   `~/bench-archive/watch_standin_194c.sh:5` sets `T0=$(date +%s)` when the
   WATCH starts and prints `SERVE LINE at ${EL}s`, so 601 s places that T0 at
   about 10:40:33.4Z, 24 s after the container start. Neither the window nor
   the 20 min 23.194 s outage depends on it.
2. **Tier A's 536 s reconciles, and it shows the armed timer did not fire
   it.** DERIVED HERE: 11:00:31.036 - 10:51:39.036 = 532.000 s, and
   `tier-a-restore.sh` measures from a `T0` set before it stops the stand-in,
   which puts T0 at about 10:51:35.04Z, 4.0 s earlier -- consistent. The
   restore therefore ran **22 min 34 s before the unit's armed
   `11:14:09 UTC` fire**, so it was run by hand at the verdict and the timer
   was disarmed unfired. The guard's value here was that it existed, not that
   it fired.
3. **Relayed, not reconcilable here**: the 32 `Application startup complete`
   lines and `StartedAt` 10:51:38.803Z; the image id, 18,186,256,536 B size,
   `RepoTags`/`RepoDigests`, the 5 `Binds`, `SecurityOpt`, `NetworkMode`,
   `ShmSize`, `Memory` and the `Config.Cmd` read-back; the generation
   (`finish_reason=stop`, `'ready'`, `prompt=19 completion=2`); and every boot
   figure from `kv_cache_utils.py:2850`/`:753`, `gpu_worker.py:854`,
   `kernel_warmup.py:174`/`:187`/`:252` and `entry.py:139`. Three OTHER boot
   citations ARE corroborated from a file in hand, attempt 2's saved log
   `~/bench-archive/194/standin-boot-b.log`, which carries the same message
   strings at `interface.py:1051` (printing 1504), `model_runner.py:424` and
   `default_loader.py:575`. The create-time facts are corroborated against
   `bench/194/stage3/standin_create_c.sh`, which is in the tree, and
   `/etc/docker/daemon.json`, which is a file.
4. **Two internal checks that do pass**, DERIVED HERE and worth stating
   because they are the only cross-checks available on relayed figures:
   596,603 / 262,144 = 2.2758 -> the reported 2.28x maximum concurrency, and
   2960 appearing twice from two different components (`interface.py:1051`
   and `kv_cache_utils.py:753`).
5. **The 194c boot log is SAVED** (done 2026-10-16T12:3xZ, after this
   section was written, which is why the sentences below are in the past
   tense of a thing that had not happened yet): `~/bench-archive/194/stage3/
   194c-boot.log`, 245 lines, 46,121 B, sha256
   `b98ed30f769179859a26243d...`, carrying the stand-in's own serve line
   and `interface.py:1051`'s 2960 line as primary evidence rather than as
   quotation. 0 `request_logger` lines in it, so it carries no request
   bodies (`--enable-log-requests` was asserted absent on the created
   container). The path and sha are HERE because the 5 MB rule puts them
   in the results file and not only in a commit message -- they were in
   the commit message alone until this edit. The original owed item,
   verbatim and still the reason it mattered:

   **The 194c boot log was not saved and should be.** Attempts 1 and 2 both
   left one (`~/bench-archive/194/standin-boot.log`,
   `standin-boot-b.log`); the successful attempt left only
   `~/bench-archive/194c-window.txt`, three lines -- **and its
   `SERVE_LINE_TS=2026-10-16T11:00:31.036156589Z` is TIER A's serve line, not
   the stand-in's**, which a later reader would reasonably take for the
   stand-in's. **The stand-in's own serve stamp 10:50:34.406864934Z exists
   nowhere but in this file.** Save the log before that container is removed;
   every figure in S3.5 currently has exactly one copy, in prose.
6. **ABSENT, with its reason**: no latency figure of any kind for the b12x
   stand-in. S3.2 says why that is deliberate, and stage 4 is where it is
   taken with an interleaved control.

## Stage 4, the bench against the live engine

**Not taken yet.** No interleaved TTFT or decode figures, no tool-call parse
run, no read by Ryan.

## Stage 5, the cutover

**Not taken yet.** Tier A is unchanged and still serving the live checkpoint;
no image baseline moved, no container renamed, no knob re-resolved.
