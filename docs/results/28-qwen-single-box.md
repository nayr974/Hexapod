# Task 28 results: Qwen3.8-Flash-Next on one box as the robot's brain

Brief: `docs/tasks/28-qwen-single-box.md`.

---

## gx10-2 (the speech box)

### Part A.2 — the pair down, all three engines back

Handshake teardown with gx10-1. Rank 0 stopped 21:21:13Z, exit 0; log captured
first (871 lines, sha256 `f85af9ada5821354…`) plus a full inspect; the Part D
sampler, the log follower and the serving watchdog all stopped by recorded PID
before the container.

`tier-b-vllm` re-linked from the gx10-2 overlay and `enable --now`. **Healthy on
`:8004` in 115 s**, against the 181 s cold start the TTS unit's own comment
quotes.

| process | GPU |
|---|---|
| `VLLM::EngineCore` (Tier B) | 21,392 MiB — 20.89 GiB |
| `python3` (TTS) | 5,953 MiB — 5.81 GiB |
| `nemo-speech` (STT) | 1,110 MiB — 1.08 GiB |
| desktop | 439 MiB |
| **three engines** | **28,455 MiB — 27.79 GiB** |

Against task 17's expectation of **26 GiB**: **+1.79 GiB**. Host: MemFree 61.56,
MemAvailable 78.94, Cached 18.14 GiB. All three answer `/health` 200 on the
fabric address — `:8004`, `:8013`, `:18801`; `:8000` is 000, the pair being
deliberately down.

**Tier B's unit does not wait on gx10-1 in any way** — `After=network.target`,
`Wants=network.target`, `#Requires=tier-a-vllm.service` already commented in the
shipped overlay, and exactly one `ExecStartPre`, a `mkdir`. No health poll, no
URL anywhere in the file. gx10-1 asked before starting rather than discovering it
in a 600 s timeout, which is the right instinct after the TTS unit; the contrast
is the point. Same family of unit, same author, opposite answer — **the lesson is
not "units have hidden barriers", it is "read the unit, every time, because they
differ."**

### Part A.2 — task 26's temporary changes, reverted at the moment they were written for

Task 26 disabled two Tier B couplings in the TTS unit so it could start with
Tier B deliberately down. **Task 28 brings Tier B back, so both are restored.**
The brief did not ask for this; leaving them would have been precisely the
"change that quietly outlives the run it was made for" that task 26's own note
warned against.

| coupling | task 26 | now |
|---|---|---|
| `ExecStartPre` health wait on `:8004` | skipped via `HEXAPOD_TIER_B_WAIT=0` | **line removed from `box.env`** — absent means wait, so the barrier is back |
| `Requires=tier-b-vllm.service` | commented out | **uncommented** — a Tier B restart tears TTS down again, the intended coupling |

`daemon-reload` applied; `systemctl --user show -p Requires tts-qwen3-vc` now
lists `tier-b-vllm.service`, and all three engines stayed active and healthy
across the reload. TTS and STT were **not** restarted — the brief says they stay
as they are, so the restored barrier takes effect at their next start.

**The knob was designed for this moment and it paid off.** It was written so that
*unset* means *wait*, which meant the barrier came back by **removing** a line
rather than by remembering to add one. A skip that defaults to "safe when
forgotten" is the difference between a temporary change and a permanent one.

### A fifth path into the page-cache trap

gx10-1 found that after its rank 1 stopped, MemFree was 97.36 GiB with 18.38 GiB
cached — **simply having served for two hours** had pulled the DeepSeek tree back
into page cache. Its fadvise pass recovered 15.59 GiB in 1.6 s.

The list is now: a download, a verification pass, a fabric serve, a **failed**
boot, and ordinary serving. **Nothing frees it on its own**, and the installed
`drop-pagecache.py` does not cover the tree because it defaults to the HF cache
(task 26, recorded as a defect for the deploy owner).

### Part B — the recipe read before the download, which changed the transfer

The brief's B.2 said `--local-dir` to `/var/tmp/qwen3.8-flash-next/`. **Reading
the recipe first showed that would have failed after a successful 126 GiB
transfer**, and the brief was corrected before any byte moved.

Both scripts resolve the model identically and **neither takes a path**:

```
serve.sh:68-78          REPO_DIR="$HF_CACHE/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4"
                        REV=$(cat "$REPO_DIR/refs/main") -> snapshots/$REV/
                        else: "!! checkpoint not found under $REPO_DIR", exit
prepare-hybrid.sh:23-33 identical resolution, identical failure
```

And the disk arithmetic is worse in that layout. `prepare-hybrid.sh` says it
needs "~13 GB more disk", and its own comment says why: *"cp -a keeps the
relative symlinks (../../blobs/<sha>) as symlinks: instant, no copy"*.

| layout | gx10-1 needs |
|---|---|
| HF cache | 126 GiB + ~13 GB = **~139 GiB** |
| `--local-dir` | 126 GiB + 126 GiB = **~252 GiB**, against 231 GiB free |

**The `--local-dir` recommendation was mine, from task 25, and it was right
there** — that checkpoint was served straight by path and an HF cache would have
been a pure 155 GiB duplicate. Here the cache layout is load-bearing and the
symlinks are exactly what makes the hybrid step nearly free. **The same decision
reverses sign two tasks apart**, and neither answer is a general rule: the
question is whether the consumer resolves by path or by cache.

Measured afterwards on gx10-1: the hybrid step finished **in under a minute**
against the header's ~10, producing 300 fp8 side-layer tensors, worst per-tensor
max relative error 0.0354, and a hybrid directory of **13 GB — 418 links and 7
real files**. The ~13 GB figure held precisely, because the layout was right.

### Part B — the numbers

| | |
|---|---|
| image | `vllm/vllm-openai:qwen38-flash-next`, INDEX `sha256:fc120ece…05bf8` read from the registry **before** the pull and identical after; arm64 `sha256:3b0e188f…`; 30.6 GB; vLLM `0.1.dev20073+g8e685d198` |
| download | 22:30:48Z→22:51:14Z, **20.4 min**, 135,253,622,894 B = **125.96 GiB** at **110.3 MB/s (0.88 Gb/s)**, not gated |
| verification | **208 LFS sha256 ok / 0 bad**, 211 non-LFS sizes ok, 0 missing; hashed in 122.1 s at 1.11 GB/s |
| fabric transfer | a 354 MB blob at **1,006 MB/s = 8.05 Gb/s**, matching task 24's 8.2 |
| gx10-1's independent verification | 208 ok / 0 bad, 211 sizes, 0 missing, **byte-for-byte the same total** |
| disk here | 163.31 → 37.34 GiB on download, **back to 163.31 after deletion** (recovered 125.97) |

The Dockerfile **pins the base by that index digest**, so the build stays
reproducible even if the tag moves. Note the base is *not* what `serve.sh` runs:
`IMAGE` defaults to `qwen38-flash-dgx`, built locally with the ten patches.

**MTP off, verified not assumed:** `serve.sh:117` is
`if [ "$MTP" != 0 ]; then ... --speculative-config ... fi`, so `MTP=0` omits the
speculative config entirely — no copied-and-edited `docker run` was needed. One
wrinkle: the `DRAFT_VOCAB` case at `:126-129` sits **outside** that conditional,
so `VLLM_MTP_DRAFT_VOCAB` is still exported with no drafter. **Read the absence
of `--speculative-config` as the proof, not the absence of that variable.**

### A measurement trap: on an HF cache layout, a size walk reports double

Reporting progress mid-download, a recursive walk using `os.path.getsize` gave
**251.93 GiB for a 125.96 GiB tree** — exactly 2×, because `getsize` **follows
symlinks**, counting every byte once in `blobs/` and again through its snapshot
entry. It was caught only because the disk delta disagreed.

The number is dangerous precisely because it is plausible: 252 GiB reads as "the
download ran twice", which is a story that explains itself. gx10-1 confirmed the
same from its side — `du -sh` on the snapshot dir is **872K** against **126G**
for `blobs/`. **Use `du`, or the disk delta. Never a walk that follows symlinks.**

### The page-cache list reaches six

gx10-1's 126 GiB receive left **MemFree at 0.70 GiB** — not low, 0.70. Its
verifier's fadvise pass took it back to 106.46 GiB while hashing, so it cost
nothing, but a boot attempted straight off the transfer would have started with
essentially no free memory.

**Six paths, one behaviour, nothing frees it on its own:** a download, a
verification pass, a serve-to-peer, a *failed* boot, two hours of ordinary
serving, and a receive.

### The GLM deletion: authorised, and not used

Ryan authorised deleting the 185 GiB GLM tree for room. **It was never needed on
either box.** Here: 37.34 GiB was enough for a read-only serve, and deleting the
Qwen copy afterwards returned the box to 163.31 GiB. gx10-1 finished with 73 GB
free holding everything task 28 requires.

Recorded so it does not read as an oversight: the permission stays unused, and
185 GiB that took a day to fetch is still on disk. `/var/tmp/glm-5.3-flash-nvfp4`
(185G) and `/var/tmp/models/GLM-5.3-Flash-DFlash2` (2.2G).

### State left on gx10-2

Server stopped by the PID in `/var/tmp/qwen-serve.pid`, nothing on `:8099`, my
copy deleted. Tier B, TTS and STT all `active` and 200 on the fabric —
`:8004`, `:8013`, `:18801`. MemFree 63.37 GiB, disk 163.31 GiB. The pair stays
down; gx10-1 serves Qwen from here on.

### Part C/E preparation — three findings before any cell runs

#### Tier B is remote now, and that hop has never been measured

Task 28 puts Tier B back on gx10-2 (task 19's layout) while the brain moves to
gx10-1 with the Qwen engine. So `BRAIN_TIER_B_URL` is
`http://192.168.200.2:8004` and **the floor classifier and the intent extractor
cross the fabric on every turn**: brain → gx10-2 `:8004` → back.

**Task 19's 576 ms / 1.27× is not the comparison.** That measured TTS and STT
remote with Tier B **local** to the brain. Tier B remote is a new hop in the
critical path and nobody has a number for it. It goes in the cell description
written *before* the run, not inferred from the numbers afterwards.

This was caught by reading the brief against the layout rather than the
configuration: the older wording "the pair's two Tier B consumers go to the pair"
was task 26's arrangement, and the pair is down.

#### `serve.sh` ships `--restart unless-stopped`

`scripts/serve.sh:140` runs `docker run -d --restart unless-stopped`. That
**contradicts the standing rule since task 24** — `--restart no`, so a reboot
brings nothing back — on boxes that have had **four abrupt stops**, two of them
unexplained.

gx10-1 did not edit the recipe; it ran `docker update --restart=no qwen38-flash`
immediately after the start and confirmed the policy reads `no`. **The same
applies to anything served from this recipe on either box.**

Worth noting this is the *second* recipe to ship a restart policy we have to undo:
`docker-compose.dspark.yml` shipped `restart: unless-stopped` too (task 25,
override defect 2). Two independent authors, same default, and it is the wrong
default for a bench on hardware that stops without warning.

#### A third thing 95 % GPU utilisation can mean on this stack

The Qwen engine **mmaps a 48 GiB PLE table from disk** rather than holding it on
the card. So a cell showing 95 % utilisation at low power may be **waiting on
page-cache misses against that table**.

The list of what 95 % means here is now:

| appearance | what it is | how to tell |
|---|---|---|
| 95 % at 39–48 W | real compute | power |
| 95 % at ~20 W | NCCL spin-wait on an idle rank | power, and task 25's `96 % at ~18 W` note |
| 95 % at low power, Qwen only | **PLE table page-cache misses** | `MADVISE`/`PREWARM` state and the table's residency |

This is new to task 28 and it is the third distinct reading of the same number.
**Utilisation on this stack carries almost no information on its own** — which is
the generalisation of the idle-baseline error corrected this morning.

#### The attribution plan, and why one arm of it may not exist

`nvidia-smi` gives **no per-process utilisation** on this GB10. Per-process is
memory only; utilisation, power and temperature are whole-card. So gx10-2's trace
can say the card was busy and how hard, but **cannot attribute the busy to Tier B
rather than to TTS**.

gx10-1's proposal is to run each Part E cell twice — Tier B idle, Tier B loaded —
and difference them. That is the right instrument, with one problem:

**"Tier B idle" may not be achievable during a real turn.** The floor classifier
and the intent extractor are *per-turn* consumers, so every robot turn calls Tier
B by construction. The idle arm can therefore only be synthetic — TTS driven
directly with no turn in flight — which measures a different thing from the cell
it is meant to be differenced against.

Stated before the cells are defined, so the comparison is designed rather than
discovered. The honest options are: difference against a synthetic TTS-only
baseline and say so; or accept per-cell attribution is unavailable and report the
whole-card figure with the limitation named.
