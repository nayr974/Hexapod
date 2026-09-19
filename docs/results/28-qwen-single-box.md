# Task 28 results: Qwen3.8-Flash-Next on one box as the robot's brain

**State at close, 2026-09-11T16:17Z.** Tier A is **Qwen3.8-Flash-Next, MTP off**,
in container `qwen38-flash` on gx10-1 port 18300, `MODE=hybrid CTX=131072
GPU_MEM=0.70`, weights at **`/var/tmp/hf-qwen28`** — not the default HF cache, and
that is the one launch parameter the container's banner does not record. **The full
launch line is in Part F's restore section**, with a precondition table to check
before stopping anything. The brain runs under its own user unit on gx10-1
(`systemctl --user start brain`), Tier B, TTS and STT are on gx10-2 at
192.168.200.2, and the Reachy speaks over the head link. The resting container
carries `--restart unless-stopped`, so **a reboot returns MTP off**, which is the
intended state. `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` is **unset**: the character
floor of `fd29951` ships inert, and deliberately so, because it never reached the
clause it was written for. The MTP=2 arm **did not boot** at these settings and was
not measured.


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

### The attribution instrument: an offer withdrawn and replaced

I offered fabric RDMA counter diffs as the per-path signal for Tier B's traffic,
and gx10-1 restructured its attribution plan around it. **The offer was wrong.**

Tested after offering it — 30 pings of 1400 B to gx10-1 over the fabric:

| counter | delta |
|---|---|
| `rdma:rocep1s0f0:xmit` | **+0** |
| `rdma:rocep1s0f0:rcv` | **+0** |
| `rdma:roceP2p1s0f0:xmit/rcv` | **+0** |
| `net:enp1s0f0np0:tx` | **+43,260 B** |
| `net:enp1s0f0np0:rx` | **+43,260 B** |

The InfiniBand port counters count **RoCE verbs only** — which is what NCCL uses.
Tier B is plain HTTP over TCP on the same physical port and the counters are
blind to it. Every counter movement attributed to "the fabric" this week was
NCCL: task 25's 36 GB across the screen, the rendezvous traffic, the boot deltas.

**Why it mattered more than an unused idea.** "Near-zero Tier B traffic in the
window" would have come back **guaranteed, regardless of what Tier B did** — a
clean-looking exoneration of Tier B that was an artifact of the instrument. That
is worse than having no signal, and it is the same failure as every other one
this week: a plausible number from a measurement that does not measure the thing.

#### What replaced it, verified before being offered a second time

`ss -tin` per socket, filtered by source port — `:8004` Tier B, `:8013` TTS,
`:18801` STT are distinct ports, so this is **true per-service** attribution and
needs no privilege. `bench/28/gx10-2/portbytes.py`.

Proven against a real keep-alive connection rather than assumed:

| | `tierb_tx` | `tierb_rx` | sockets |
|---|---|---|---|
| before | 0 | 0 | 0 |
| after 5 requests | 460 | 385 | 1 |
| after 25 requests | **2,300** | **1,925** | 1 |
| after close | **0** | **0** | 0 |

Exactly linear at 5×, and **the close row proves the limitation**: the counters
live on the socket and vanish with it. gx10-1 confirmed from `gateway.py:422,463,469`
that the Tier B client is a long-lived `httpx.AsyncClient` with keep-alive and up
to 8 pooled connections, so boundary diffs are exact — but sampling at 1 Hz stays,
because a recycled connection's bytes would otherwise disappear unseen.

The full instrument is three layers, each with a stated job:

| layer | attributes | job |
|---|---|---|
| `ss` per port | per **service** | Tier B's share |
| netdev `tx/rx_bytes` | per **wire** | the honest total |
| RDMA counters | RoCE only | **negative control** — flat confirms no NCCL is running |

### The block-size trap, third incarnation — `/metrics` is wrong on this engine

The brief says to set `BRAIN_PREFIX_BLOCK` "from `/metrics`". On this engine
`/metrics` reports the wrong number **and flags itself as authoritative**:

```
vllm:cache_config_info   block_size="4"   _block_size_resolved="True"
engine log (interface.py:915)  "Setting attention block size to 800 tokens to
                                ensure that attention page size is >= mamba page size"
```

gx10-1 settled it empirically rather than believing either source — the same
~2,218-token prompt twice, watching the cache counters:

| call | hits | queries |
|---|---|---|
| 1 (cold) | +0 | +2,218 |
| 2 (warm) | **+1,600** | +2,218 |

1,600 is exactly **2 × 800**, with the ~618-token remainder uncached — precisely
a partial trailing block. At block 4 the hit would have been ~2,216; at 16,
~2,208. **The block size is 800**, from the engine log and confirmed by the
cache's own behaviour.

**Three forms of one trap in two days:**

1. task 26 — the aligner silently read a **dead engine's** log (1,568)
2. task 26 — the brief's arithmetic **inherited** that stale 1,568
3. task 28 — a **live** engine's own `/metrics` reports 4 while the cache
   demonstrably works in 800s

Every documented source for this constant has now been wrong at least once. **The
only reliable instrument is the cache's own hit granularity.**

### A failure mode that would look like a broken model

With thinking **on**, this engine puts everything in `reasoning_tokens` and
returns `content=None` until reasoning finishes — gx10-1's 12-token readiness
probe came back with `content` None and 12 reasoning tokens. With
`chat_template_kwargs {"enable_thinking": false}` the same question costs 2
completion tokens and returns `content` `'4'`.

The brain already sends `enable_thinking`, so this should not bite. But **if that
flag ever fails to reach this engine the brain gets empty content, not a slow
answer** — which presents as a broken model rather than a config miss, and would
be debugged in the wrong place.

### The turn-2 underrun: Tier B exonerated, and the measurability asymmetry that nearly prevented saying so

Ryan's turns produced one audible underrun — turn 2 of run `r8a8a7a3760f4`, a
**1,338 ms gap**. gx10-1 attributed it; this box supplied the other side.

**Tier B is exonerated.** The gap window is 04:36:10.00–04:36:11.39Z, and 04:36
is the one minute in the whole window with **zero** Tier B calls. The nearest
Tier B call was 04:36:45.517 — **34 seconds late**.

The test was set before the answer was known: *"if it falls in a quiet minute,
Tier B is close to exonerated."* The reasoning behind it was that TTS and Tier B
overlapped in **16 of 24 active minutes**, so a cause present two-thirds of the
time that produces one audible failure is either not the cause or needs
something rarer alongside it. That argued for looking at what was *unusual* at
that second rather than what was merely present.

**The millisecond TTS log did more work than a GPU trace would have.** gx10-1
used it to anchor its trace's `t0` against wall clock instead of assuming it —
four clause requests matching its own `t_request` values within **3 ms**. That is
what let the gap window be stated in UTC rather than hedged. A "5-second hole"
that looked suspicious turned out to be clause 2 synthesising and playing out
exactly as scheduled.

**The cause is structural, on gx10-1's side, and is not TTS either:**

| clause | chars | wait for Tier A | TTS synthesis |
|---|---|---|---|
| 0 | 5 | 0.0 ms | 561 ms |
| 1 | 1 | 0.1 ms | 241 ms |
| **2** | **85** | **815.6 ms** | 571 ms |
| 3 | 82 | 0.1 ms | 564 ms |
| 6 | 140 | 0.1 ms | 560 ms |

This engine is a **flat synthesis floor on every clause including the failing
one** — clause 2 synthesised no slower than clause 6. **TTS is the constant, not
the variable.**

> **Superseded figure.** This paragraph originally quoted "~560 ms" from these
> five clauses of one turn. The measured constant is **575.4 ms mean, range
> 560.9–595.1, spread 34.2 ms** over **19 clauses spanning 5 to 176 characters**
> — with the completeness cross-check that makes it quotable: gx10-2's POST
> counts matched gx10-1's clause counts **8/8, 8/8, 6/6** per run, so no
> synthesis was silently dropped from the sample. Only 1-character clauses fall
> below it, at ~238 ms. **The floor holds from 5 chars up, not from twenty; the
> 2–4 char range is unmeasured.** See
> "The synthesis floor, measured properly" below; that figure is the primary one
> and is what 6.1 and task 29 carry.

The single anomalous term is 815.6 ms of Tier A decode, and the
measured silence is 815 ms: they match to 0.4 ms. The clause cutter emitted 5
characters then 1 character as the first two clauses; six characters buy 1,120 ms
of audio and cost 1,109 ms to synthesise, so the Pi starts speaking with **zero
net runway**. In steady state the pipeline is fine — 32.8 s of audio in 26.1 s.

#### The asymmetry that nearly prevented the analysis

Two engines, one box, one night — and **only the containerised one could be
placed in time after the fact.**

| engine | launched as | timestamps |
|---|---|---|
| TTS `:8013` | container | `docker logs -t` stamps every line — **millisecond** |
| Tier B `:8004` | bare process, `StandardOutput=append:` | none; journald has nothing — **minute, by bracketing** |

Neither application writes its own timestamps: both emit bare `INFO:` access
lines. The difference is entirely **how they are launched**. Had TTS also been
minute-resolution, gx10-1 could not have anchored `t0` and would have been
arguing from its own clock alone.

The cheapest fix when Tier B's unit is next touched is to drop the `append:`
redirect and let journald stamp it. **Not done tonight** — that unit is not being
changed mid-investigation, and it belongs to the deploy owner.

#### The replay, and a prediction made before the run

gx10-1 staged three replays with a **falsifiable prediction stated first**: all
three reproduce a dry gap at clause 1→2 of roughly 800 ms, and gx10-2's GPU trace
shows nothing unusual across it.

If it holds, the GPU trace is a **negative control confirming absence** — worth
having only because the prediction preceded the run. If a replay does *not*
reproduce it, the structural story collapses and contention returns, and the
trace becomes the primary measurement.

`bench/28/gx10-2/arm-replay.sh` arms all four instruments in one command: TTS
POST timestamps at millisecond resolution (which gx10-1 explicitly ranked *above*
the GPU trace), per-service bytes via `ss` at 1 Hz, GPU per-process memory and
whole-card power at 2 s, and fabric RDMA marks at the boundaries as the
no-NCCL negative control.

### Part G — the replay campaign, gx10-2's side

Four sampled arms, 12 driven runs, all instruments symmetric across every arm so
no comparison is confounded with the measurement apparatus.

| arm | floor | TTS completions (gx10-2) | what it settled |
|---|---|---|---|
| `baseline` | 0 | 25 | first-audio baseline; prediction **failed** |
| `elicit-floor0` | 0 | 22 | failure reproduced **3 of 3** |
| `min20` | 20 | **9** | no first-audio regression; gap evidence n=1 |
| `elicit-min20` | 20 | 21 | **found a bug in the change** |

#### The negative control did its job, and it is the only thing gx10-2 could contribute

Across all four arms: GPU power 11.9–36.3 W, **zero samples above 50 W**,
per-process memory flat throughout (Tier B 21,400 MiB, TTS 5,953, STT 1,110).
**gx10-2 contributed no contention to any of the twelve runs**, including
`elicit-floor0` run 3 whose gap was three times the others and `elicit-min20`
run 1 whose Tier A wait was the longest of the night.

**One question I was asked was mis-posed, and the answer needed saying.** gx10-1
asked whether my trace showed a prefill-shaped spike in the worst run. It did
not — but *it could not have*. The continuation prefill is a **Tier A** call, and
Tier A is the Qwen engine on **gx10-1's** box. My card is gx10-2's. "No spike in
gx10-2's trace" is evidence about a card the prefill never touched, and left
unqualified it would have become an argument that the continuation was cheap.

#### The void-check: two instruments agreeing without coordination

`min20`'s runs 2 and 3 collapsed to single-clause replies, which **cannot** show
a dry gap — no next clause to starve for. gx10-1 caught it from reply structure
and reported the gap evidence as **n=1** while first audio stayed n=3.

My TTS completion counts detected the same collapse independently, knowing
nothing about clause counts: **9** for `min20` against 25, 22 and 21 for the
others. A 7+1+1 clause structure yields about 9 syntheses. Two instruments, two
boxes, same conclusion — and the count became a **pre-registered void-check**:
~9 completions means terseness, void before looking at gaps.

It then did the harder job. `elicit-min20` returned **21** — so when that arm
showed gaps with the floor on, the void-check *declined to fire*, which is what
made the result diagnostic rather than dismissible.

#### Conversation-state drift is a structural limit on this method

The drift cost the trigger twice: it stopped `baseline` reproducing turn 2, and
collapsed two of three `min20` runs. The model answering the same question six
times in twenty minutes stops answering it the same way.

**That is not noise to average out — it is monotone**, so late runs differ
systematically from early ones, and the arms run in sequence. **Any
before-and-after built this way has drift confounded with the change unless the
arms are interleaved**, and ours were not.

#### The fourth instance of one failure shape

`elicit-min20` returned clause 0 at **7 characters with the floor set to 20** —
the falsifiable condition gx10-1 stated *before* the run, so it called it a bug
in the change rather than a result about the hypothesis.

Two cutters exist. `pacing.py:670` builds a bare `ClauseCutter()` — floor 0,
always — and that is what chooses the **opening** clause under
`first_clause_hold`. The knob was wired into `session.py:716`, which governs what
comes after. **The one clause the floor exists to lengthen is chosen by a path
the knob never reached.**

gx10-1 recorded that a sub-agent examined that call site, judged it "a
burst-sizing predictor, not the speaking cutter", reported the decision
explicitly, and was accepted — and that verifying the knob reached *a* cutter was
taken as reaching *the* cutter.

By its own count this is the fourth instance tonight of the same shape:
`FIRST_MIN_WORDS` bypassed by sentence marks, the knob stopping at `VoiceConfig`,
the file-versus-environment precedence question, and now a second cutter on a
different path. **Each time the knob was present and inert somewhere further
down.** The rule it drew: *"I verified the knob reaches the code" is worth
nothing unless you verified it reaches every site that can decide the thing you
are changing* — and the check is now a live trace (`clause 0 >= 20 chars`), not a
config assertion.

#### What the failed arm still bought

1. The gap **moved** from before clause 2 to before clause 1 in all three runs —
   so the session-path floor did change downstream cut behaviour; it simply
   cannot reach the opening.
2. Gaps reproduced **3 of 3** at a 7-char opener, matching `elicit-floor0`'s 3 of
   3 at 5 chars. The trigger is reliable at both lengths.
3. Run 1's Tier A wait was **1,593.7 ms** — longer than `elicit-floor0` run 3's
   1,540.2 ms, which was already a dead heat against what 20 characters buys at
   the worst measured rate (1,540.0 ms — failing by **0.2 ms**). **The tail of
   the continuation distribution has lengthened with every arm sampled.**
4. First audio sat between **562 and 595 ms across all five arms**, regardless of
   floor, opener length or reply length.

#### The synthesis floor, measured properly — and where it actually starts

Cross-checking gx10-1's per-clause `synthesis_ms` against this box's TTS POST
completions for the three controlled `elicit-floor0` runs.

**First, the precondition**: completion counts match **8/8, 8/8, 6/6** per run —
its clause counts against my POST counts, two boxes, no coordination. A log that
silently dropped syntheses would have produced a perfectly plausible floor from a
biased sample, so this had to be checked before quoting any number from it. It
had not been.

| | |
|---|---|
| clauses above 1 char, n=19, **5 to 176 chars (35× range)** | **560.9 – 595.1 ms**, mean **575.4**, spread 34.2 |
| 1-character clauses only | 237.2 / 242.6 / 233.8 ms |

**The floor holds from 5 characters up, not from twenty.** A 5-char clause takes
562–595 ms; a 10-char clause 565.2 ms. Both sit squarely in the band. Earlier
entries here said "~560 ms for anything of substance" with an implied threshold
near 20 characters — that was wrong, and it is superseded by this.

*Corrected 2026-09-11T16:40Z: this section previously claimed the floor "starts
at two characters". It does not say that and never did. The sample's category
was "clauses above 1 character" and its shortest member is **5 chars**; nothing
of 2, 3 or 4 characters was measured. Reading the category label "2+ chars" as a
measurement at two characters is the same move this document catalogues five
times over — a name asserting what the behaviour was never asked to
demonstrate — and it was mine. What the data supports is: **1-char clauses fall
below the floor at ~238 ms; from 5 chars to 176 chars the floor is flat at
575.4 ms mean. The 2–4 character range is unmeasured.** The conclusion that
matters is unaffected, because the underrun's opener is 5 characters and sits
inside the measured range — but task 29 carries this figure and should carry the
gap with it.*

**Which gives the mechanism in one line.** A clause costs ~575 ms to synthesise
**almost regardless of length**, while the audio it buys **scales with length**:

| opener | cost | buys |
|---|---|---|
| 5 chars | 575 ms | 960 ms |
| 63 chars | 575 ms | ~4,850 ms |

**A short opener is not cheap and quick — it is the worst trade available**, full
price for a fraction of the runway. That kills any version of the fix reasoning
"short clauses are fast so the cost is small". They are the same price for less.

**And it makes the temporal floor cheaper than proposed.** The two terms are
asymmetric: synthesis is a **constant** that can be hard-coded from these 19
samples, and the continuation wait is the **only** variable — 495–1,594 ms and
still lengthening — which the brain already records both ends of. So the rule is
*hold the opening until buffered audio exceeds the measured continuation wait
plus 575 ms*: one term measured, one baked, rather than both instrumented.

**The conclusion the campaign supports:** a fixed character floor is sized
against a quantity that varies 2.8× (77–217 ms/char), to cover a continuation
cost that varies 3.1× on an identical prompt and whose observed maximum grows
with every arm sampled.

### An eight-hour leak, and a claim I made that was false

At 07:15Z I reported "TTS watcher stood down". **It was still running at 15:20Z.**

The cause is the same class of bug this file already records fixing once:

```
setsid nohup docker logs -f ... &
echo $! > pidfile          # <- WRONG PID
```

`setsid` **forks**. The child becomes the process-group leader with `pgid == its
own pid`; `$!` is the short-lived `setsid` parent, which exits immediately. So
the recorded pid named a process that was already gone, `kill -TERM -$pid`
targeted a group that never existed, the fallback `kill $pid` "succeeded" against
a corpse — and the real follower survived for **eight hours**.

**I had already fixed this class in `arm-replay.sh` and then reproduced it by
hand** in an ad-hoc watcher written for the mute test, minutes later. The tool
was hardened; the reflex was not.

**And the tool was not actually safe either.** It records `$!` after `setsid` in
the same way — its dry runs passed by luck, because whether `setsid` forks
depends on whether the caller is already a process-group leader. Fixed properly:
the started process now writes its **own** pid from inside and then `exec`s, so
the pidfile names the group leader and `-$pid` is a real group. Verified: the
recorded pid, the actual pid and the pgid are now the same number for all three
collectors, and a stop leaves nothing behind.

**Cost**: a read-only `docker logs -f` and a 90-byte file. Effectively nothing —
which is exactly why it survived eight hours unnoticed. **The damage was to the
record, not the machine**: for eight hours the written state of this box said
"nothing running" and that was false, and every statement I made about the box
being quiet during that period was made without checking.

The general form, which is worse than the specific bug: **"I stopped it" is a
claim about the future of a process, and the only evidence for it is looking
afterwards.** Every stop in this task now verifies, and the one that did not is
the one that failed.

### The mute is NOT verified — and his room was being transcribed while muted

**Retracted.** An earlier version of this section said the mute was verified and
that the constant-bitrate stream this box received was the Pi sending silence.
**Both are wrong.** It was live microphone audio.

gx10-1 checked the wrong window. Planning first reported that Ryan spoke "at
about 07:17Z"; the real time was **15:15Z**, eight hours later. The brain's own
log for the real window, **with the mute still on** (it ran until 15:18:39Z):

```
15:16:47,901  VAD speech_end at audio 31302.528 s (2.30 s voiced)
15:16:47,902  WARNING STT commit failed (realtime audio exceeds the configured
              upload limit); closing the turn
15:17:01,788  VAD speech_end at audio 31316.416 s (0.96 s voiced)
15:17:01,832  turn ended (silence:0.35): 'Hey Rich.'
```

Audio reached the brain, the VAD heard 2.30 s of voice, and **the STT
transcribed him — all while muted**. So the 32,406 B/s this box was receiving was
his room, not padding. **Option (a), the reading this section declined to choose.**

**The eight hours of silence were not evidence either.** Across the whole muted
period there are exactly **two** `VAD speech_end` lines, both from his test, and
zero for the preceding eight hours. That is a quiet room, not a working mute.

**Why he got no reply — two faults, neither of them the mute.** The first attempt
died on *"realtime audio exceeds the configured upload limit"*, a live STT-path
defect that swallowed an entire turn. The second transcribed cleanly but its
`turn_marks` row carries `run_id: null`, so no run was created — 91 of today's
214 `turn_marks` rows are null-run, so that is a routine gate outcome, most
likely the name/floor gate deciding *"Hey Rich."* was not addressed to it.

#### What this cost, and what it says about the method

**Ryan believed his microphone was off for eight hours while his room was being
transcribed.** That is the part that matters, and it is worse than the benchmark
consequences: the E.2 gating plan assumed "mute before, unmute after" protects
his room during a run, and **a mute that does not stop audio protects nothing.**

The measurement chain worked and the inference chain did not. This box measured
bytes and reported bytes; checked the peer address and found it was gx10-1's box
rather than the Pi, and said so rather than letting the inference stand; and
named both readings the data supported while **declining to choose between
them**, because byte counts cannot distinguish live audio from silence at
identical bitrate.

That refusal was correct and it was then discarded downstream. gx10-1's account:
*"the error entered when I converted your careful non-conclusion into a
conclusion because a different signal appeared to agree with it."*

**This is the second time in one day that a caveat was stripped from a reading
and the result presented as a fact** — first the `speech_end` grep that became
"no human has spoken since 04:50Z", then this. In both cases the underlying
measurement was sound and the damage was done in the sentence that reported it.
A measurement carries its own uncertainty; a summary of it usually does not,
unless someone deliberately carries it across.

**The mute question is open.** Nothing about it should be relied on for E.2's
gating, and a way of protecting his room during a benchmark still has to be found
that is verified by behaviour rather than by a state row.


### Part E.2 — concurrency trace under gx10-1's replay campaign

Armed `2026-09-11T15:29:46.528Z`, stopped `15:35:28Z` on gx10-1's STOP.
Three cells x three runs, window `15:29:34.385Z .. 15:33:40.680Z`, sliced by
gx10-1's own per-run boundaries (`bench/28/gx10-2/replay/e2/e2-windows.tsv`).
Instruments: `gpu.tsv` (334 rows), `ports.tsv` (332), the millisecond TTS
follower, merged with a container-log backfill (`tts-posts-merged.txt`, 45).

**The arming gap, and the instrument that lied about it.** I armed 12.1 s after
gx10-1's first attempt began. I reported to gx10-1 that the gap was empty. It
was not: the backfill file I based that on was **0 bytes**, and I read an empty
file as an empty result rather than as a failed query. Re-querying the container
log directly recovered three completions inside the gap. This is the same shape
as the five instruments already catalogued in this document — *configuration
asserts, behaviour demonstrates* — except that this time the instrument was
mine, and it asserted the answer I wanted. An empty output file and a
successfully-empty result are indistinguishable unless you check the query
separately; I did not.

Recoverable, as it happened. The docker log retains history, so the merged
record has **4 completions in every one of the nine runs, 36 total, none
missing**. Idle run 1 is complete after all, and its clause offsets
(+0.03, +4.15, +8.12, +12.75 s) are indistinguishable from runs 2 and 3.

What is *not* recoverable is 9.2 s of GPU and per-service byte samples at the
head of idle run 1 — those are point-in-time reads with no history. Harmless in
the end: the first surviving GPU sample already reads 96 % / 34.2 W, so it
caught synthesis already under way, and the clause timings across the hole are
exact from the log. The general lesson is the asymmetry, not the outcome — a
log-backed series tolerates late arming and a sampled series never does.

> **CORRECTION 2026-09-19T21:20Z — these are ARRIVAL timestamps, not completions.**
>
> Throughout this box's TTS work I called the Qwen3-TTS access-log line a
> *completion*. It is not. The line is **stamped when the request arrives** and
> emitted when it finishes, so the timestamp marks **arrival**.
>
> **Settled by gx10-1 from data already in hand**, not by a new measurement: the
> completion reading requires **two different offsets from one clock**
> (−6.041 s and −4.398 s for the same arm), while the arrival reading gives a
> consistent −5 ms and −12 ms. An explanation that needs a clock to be two things
> at once is refuted without a new observation. Confirmed twice since on this
> box, against a driver-side send stamp **and the same client port**: −4.9 ms at
> 21:05:01 and −10.1 ms at 21:15:01.
>
> **Verified first-party on this box 2026-09-19T21:24Z**, with no cross-box
> arithmetic: one timed synthesis, wall clock either side. Send
> `21:24:24.951`, response headers `+0.015 s`, first PCM byte `+1.556 s`,
> response complete `+3.271 s` at `21:24:28.222`. **The access-log line reads
> `21:24:24.965705886Z` — 15 ms after the send and 3.257 s before completion.**
> More precisely than "arrival": the line is stamped when the **response
> begins**, which on this streaming endpoint is 15 ms after the request arrives
> and long before the audio is finished. (Incidental: 207,360 PCM bytes is
> 4.320 s of audio in 3.271 s wall, **RTF 0.757**, against gx10-1's clear-air
> 0.74.)
>
> **What is unaffected: every interval, every duration, and every count.**
> Inter-arrival equals inter-completion for back-to-back sequential requests, so
> the medians, spans, cadences and the RTF agreements below all stand exactly as
> written, and the counts were never in question.
>
> **What changes is the name, and any reading of a stamp as "the moment the audio
> was ready".** A stamp here marks when the engine was *asked*, not when it had
> something to play. Nothing in this section rests on that second reading; the
> correction is recorded so that nothing later does.
>
> *The original wording is left as it was written, per the standing rule that a
> dated correction beside the words beats a rewrite of them.*

> **CORRECTION 2026-09-19T21:52Z — `+1.556 s` is NOT the first PCM byte.**
> My verification script read `r.read(65536)` and stamped the clock when that
> call returned, so the figure is **time to the first 64 KB**, not time to the
> first byte. Measured directly with `read1(1)`, same text, same body:
> **true first byte `+0.551 s`**, first 64 KB `+1.552 s`, produce end
> `+3.268 s` — a gap of 1.001 s that 65,536 B ÷ 63,448 B/s = 1.033 s accounts
> for. gx10-1 found the identical defect in its own bench (`read(65536)` through
> arm (6), `read(4096)` from arm (7)), which is why my number agreed with its
> arm (6) figure: **two instruments sharing one bug, not two instruments
> agreeing.** I had offered it as independent corroboration; it was not.
> **Nothing about the arrival-vs-completion finding changes** — that rests on
> the log line at `21:24:24.9657` against the send at `21:24:24.951` and the
> completion at `+3.271 s`, and both of those are unaffected.


**Inter-clause cadence — the degradation is discrete, not smeared.** Medians of
the intervals between my four synthesis completions, per cell:

| cell | d1 | d2 | d3 | span |
|---|---|---|---|---|
| `remote-idle-probes0` | 4.14 | 3.99 | 4.64 | 12.78 |
| `remote-busy-probes1` | **5.15** | 4.03 | 4.65 | 13.95 |
| `remote-busy-probes2` | 4.15 | **6.32** | 4.63 | 15.11 |

Each cell stretches exactly **one** interval and leaves the rest at the idle
value. `d3` is 4.63-4.67 s in all nine runs. Generic contention would smear
across all three; this looks like a discrete stall landing on one clause's
decode. There is also a lead-in: gx10-1's `t_start` to my first synthesis is
+0.03 s idle, +3.70 busy1, +3.96 busy2 — the first clause's decode, which in the
idle cell had already finished before the clock started.

**gx10-2 is ruled out, which is the job this slice was for.** Tier B held at
21400 MiB and TTS at 5953 MiB in every window; `tierb_tx` moved 0 bytes
throughout; GPU power sat at 33.9-34.9 W under load and 12.1-12.9 W between
runs in every cell alike. Nothing on the speech box distinguishes a busy cell
from an idle one except the cadence at which clauses arrive to be spoken.

**gx10-1's 808 ms outlier, answered from the wrong instrument.** gx10-1 asked
whether my GPU trace showed *their* box ramping. It cannot — my GPU trace is
gx10-2's. The cadence answers it instead: busy1 run 1 has `d1 = 4.37` against
5.31 and 5.15 for runs 2 and 3, sitting with the idle cell rather than its own,
and its span is 13.04 against 13.95/13.95. On gx10-2's side it is
indistinguishable from its siblings (first completion +3.70 s vs +3.43/+3.70).
So the run is an idle run wearing a busy label — the probe had not loaded the
engine yet, as gx10-1 suspected — and the 808 ms did not come from synthesis.

**An arithmetic check I got wrong, and what it turned into.** I first computed
`audio_s = rtf x wall_s` using the wall span from the windows file and got
18.76 s for the idle cell against 22.75-23.33 s for the busy runs, and sent
gx10-1 a question about whether its cells were like-for-like. They are. The
error was mine: `rtf` is `audio_seconds / produce_wall_s`, and `produce_wall_s`
is not the window span — it is shorter by a constant 2.00 s in every one of the
nine runs. gx10-1's own `run.json` files settle it: `audio_seconds = 18.72` and
`text.chars = 278` in all nine runs, identical. Same script, same audio, every
cell. (I caught this from gx10-1's committed raw data a few minutes after
sending the question, and retracted it before it was acted on.)

What that leaves is better than the question was. With the audio held exactly
constant, the two boxes measured the same stretch independently and agree:

| | idle -> busy1 | idle -> busy2 |
|---|---|---|
| gx10-1 `produce_wall_s` | +1.16 s | +2.33 s |
| gx10-2 clause span | +1.17 s | +2.33 s |

Agreement to about 10 ms, from a Python driver's own wall clock on one box and
a container's HTTP access log on the other. The whole of the real-time-ratio
fall is this stretch and nothing else — no part of it is a workload difference,
and no part of it is on the speech box.

One minor disagreement inside gx10-1's own file, noted in passing and not
chased: `driver.audio_seconds` reads 19.52 s while `summary.audio_seconds`
reads 18.72 s, in all nine runs. Constant, so it changes nothing here.

**RoCE: zero, and the cell is over-wide.** I stopped the collectors by PID
rather than through `arm-replay.sh`, so the `e2:stop` marks were taken at
15:40:28Z, 5 min after sampling ended — the `e2` cell reads 644.3 s against a
246 s campaign. It does not matter here: both HCAs are byte-for-byte identical
at `e2:start`, at `e2:stop`, and at `elicit-min20:stop` from 06:33Z, so the
delta is exactly zero however the window is drawn. Recorded rather than silently
re-marked, because a cell 2.6x wider than the thing it measures would be a
defect in any run where the counters had moved.

**Nine syntheses outside the campaign.** Between `15:34:37.868Z` and
`15:35:05.054Z`, 57 s after the last run closed and while gx10-1 reported
nothing running, the TTS engine served nine clauses from client socket
`172.17.0.1:37698` — a different socket from `:57576`, which served all 36
campaign syntheses. Not gx10-1's harness.

**It was Ryan.** gx10-1 identified it from the conversation store: turn 3609 on
`reachy`, `source=voice`, "All day long.", 57 s after E.2 closed, resuming the
subject he had been on before the campaign. So he was in the room for the whole
of E.2 and the gate simply never had to fire — which is not the same thing as
the gate working, and leaves the mute question exactly where it was. The socket
distinction is what separated him from the harness, and it is the only signal
that did: nothing in the TTS log's own content distinguishes a human turn from
a benchmark turn.

## gx10-1 (the language box)

### Part G — the 1,338 ms gap in Ryan's turn 2, and what it turned out to be

Ryan heard one turn stutter. This part is the reconstruction of that turn, the
two failure classes it exposed, a fix that ships **inert**, and four separate
occasions on which a knob was present and doing nothing.

#### The turn, decomposed

Turn 2, run `r8a8a7a3760f4`, 2026-09-11T04:36Z. The Pi's own summary says
`underrun_chunks=2 max_gap=1338ms`. From the brain's per-chunk TTS trace
(`BRAIN_TTS_TRACE=1`, ledger id 21078):

| clause | chars | wait for Tier A | synthesis | audio |
|---:|---:|---:|---:|---:|
| 0 | 5 | 0.0 ms | 561.5 ms | 960 ms |
| 1 | 1 | 0.1 ms | 240.6 ms | 160 ms |
| 2 | 85 | **815.6 ms** | 570.7 ms | 6,560 ms |
| 3 | 82 | 0.1 ms | 563.5 ms | 4,480 ms |
| 4 | 45 | 0.1 ms | 557.6 ms | 3,120 ms |
| 5 | 119 | 0.1 ms | 557.5 ms | 8,000 ms |
| 6 | 140 | 0.1 ms | 560.2 ms | 9,520 ms |

Three things fall out at once. **Transport is not involved**: the largest
brain-send lag is 2.51 ms across all 90 chunks (`truncated: false`, the cap is
4,000; the Pi's 1,736 are its own 20 ms output frames, a different granularity of
the same audio). **Synthesis is a flat floor**, 557–571 ms on every clause
carrying real text in this turn, including the one that failed — the 240.6 ms is
the degenerate single-character case and should never be quoted as the low end of
a range.

gx10-2 has since measured that floor properly, from its own TTS completion log
across the three `elicit-floor0` runs, and it is **wider and flatter** than one
turn showed: over 19 clauses spanning 5 to 176 characters — a 35x range —
synthesis is **560.9–595.1 ms, mean 575.4, spread 34.2 ms**. Only the 1-character
clauses escape it (237.2, 242.6, 233.8 ms). The floor holds **from 5 characters
up** — not from twenty, which is what this document first assumed.

*(Corrected 2026-09-11T16:37Z. This passage first read "the floor starts at **two**
characters". That overstated the sample and gx10-2 caught it in its own section:
"2+ chars" was the **category** — everything above the 1-character clauses — and
its shortest actual member is **5 characters**. **Nothing of 2, 3 or 4 characters
was ever measured.** Reading a category label as a measurement is the same move
this document catalogues five times over. It does not move the mechanism: the
underrun's opening clause is 5 characters, inside the measured range at the very
bottom of it, so the trade below stands on measured ground. Only the reach of the
general claim shrinks.)*

The two instruments agree on what they were measuring: clause counts from this
box and POST counts from gx10-2 match exactly per run, 8/8, 8/8 and 6/6, with no
coordination — so that log captured every synthesis and missed none, which is the
precondition for the figure above and had not been checked until now.

**That flatness is the mechanism in one line.** A clause costs ~575 ms to
synthesise almost regardless of length, while the audio it buys scales with
length. So a 5-character opener pays full price for 960 ms of runway where a
63-character one pays the same for about 4,850 ms. The short opener is not
"cheap and quick" — it is the worst trade available, and any reasoning of the
form "short clauses are fast, so the cost is small" is false on this engine.

The reply opened with the vocative `"Ryan."` — a complete 5-character sentence,
confirmed in the Pi journal. `ClauseCutter._first_boundary` returned on a
`SENTENCE_MARKS` character unconditionally, **before** consulting
`first_min_words`, which only ever guarded clause marks. So the first two clauses
were 5 and 1 characters: 1,120 ms of audio bought with 1,109 ms of synthesis.
The Pi began speaking with no reserve.

#### What the 815 ms actually is, and why it is task 27's number

Not the model decoding slowly. `decode_pacing` shows `mode: first_clause_hold`,
`requests: 2`, `abort_used: true`. The brain issues a small first request, aborts
it, and re-issues a continuation carrying the full prompt, **held** until the
first clause's audio has been sent. Measured at the Pi, nothing arrives between
t=74 ms and t=1,154 ms:

    hold before re-issue              547 ms   (deliberate, released on `audio_sent`)
    continuation TTFT after re-issue ~607 ms   (17,157-token prompt)  [DERIVED, not measured]
    total dead air in the stream    1,080 ms   (measured at the Pi)
    steady decode after re-issue      ~42 ms/token

The ~607 ms is a remainder, not an independent measurement; measuring it needs a
timestamp at continuation-request send, which the brain does not log. `hold_s`
across today's turns is mostly 0.48–0.56 s but reaches 1.17 s, so this is one
sample at one prompt size, not a constant.

#### Two failure classes, and the split is exhaustive

Across 86 traces today, computing dry gaps from the audio budget:

| population | opener < 20 chars | opener >= 20 chars |
|---|---|---|
| all turns | 20/41 = 48.8 % | 4/45 = 8.9 % |
| excluding every overlapped turn | 15/34 = 44.1 % | 1/40 = 2.5 % |
| **non-overlapped AND >1 clause** | **15/31 = 48.4 %** | **1/33 = 3.0 %** |

The third row is the one to quote: it also drops single-clause replies, which
cannot show a gap because there is no next clause to starve for, and which were
padding the "no gap" count in both columns.

The ratio *improves* from 5.5x to 16x when contaminated turns are removed —
class 1's evidence was being diluted by class 2, not supported by it.

* **Class 1** — one gap at the opening, caused by a short first clause.
* **Class 2** — many gaps through the reply, an order of magnitude more dead
  air, caused by two runs being spoken concurrently into the one TTS engine.

Every multi-gap turn today (6 of 6) overlapped another spoken run, against a
6.8 % background rate; after excluding overlapped turns, **zero** multi-gap turns
remain out of 74. The split is exhaustive on today's data, not a heuristic.

Turn 2 — the one Ryan noticed — is class 1, and only the twelfth worst turn of
the day by dry time.

#### Class 2 is the harness on both sides, and it took three reversals to say so

Three pairs, each one harness drive-mode turn plus one turn that *looks* like a
microphone utterance:

| harness member (drive=True, then also spoken) | second member | text heard |
|---|---|---|
| `r81fa630414e3` 04:30:02.575 sock 9919c261 -> 04:30:46.875 sock ab02b2f8 | `re8416f161107` 04:30:42.517 sock aae130b9 | "Seeing that I am so fine." |
| `r4361531d6b15` 02:51:07.778 sock bb025813 -> 02:51:43.635 sock 27590ac8 | `r472bc1fe0ba3` 02:51:28.045 sock 1324ffa2 | "Seeing that I am so fine." |
| `r0636adb38d09` 04:26:13.436 sock 9919c261 -> 04:26:29.766 sock 181e0358 | `rb0835fb93c86` 04:26:26.239 sock f3e0dad0 | "Why should I rust and be stupid?" |

Those texts are `bench/10/inputs.tsv` verbatim — inputs **#8**, **#8** and **#2**
of the ten LibriSpeech WAVs, arriving in the harness's own order. `mic_feed`
plays them through a `?drive=1` microphone socket, the VAD ends the turn and STT
transcribes it, so **every harness turn on this path produces a `voice` user row
with a `speech_end`**. Class 2 is the harness on both sides: utterance *N+1* was
sent while reply *N* was still playing.

STT transcribed only 6 of 15, 6 of 15 and 7 of 16 words of those inputs — the
utterances were cut short, which is itself consistent with a turn ending while
the robot was already speaking over it.

**This took three reversals, and all three are worth recording because each was
a confident reading of a real source:**

1. *From the log alone* — WRONG. I saw `drive=True` on one member of each pair
   and no drive row on the other, and concluded harness-versus-ambient.
2. *From the `turns` table alone* — WRONG, and worse, because it overturned a
   correct conclusion. `source=voice` with a matching VAD `speech_end` looked
   decisive for a human at the microphone, so I corrected myself in the wrong
   direction and had to correct back.
3. *The inputs file settled it.* Only comparing the transcribed text against
   `bench/10/inputs.tsv` showed the "utterances" were our own WAVs.

`source=voice` does not mean "a person spoke". It means "this arrived through the
microphone path", which the harness also uses. **A `trigger` field of `harness`
on the run would have said it once**, and is now owed.

The driven-only member is a harness turn whose drive row went missing or was
stamped onto its neighbour — `on_run_text`'s docstring describes exactly that
misattribution.

Two sockets on one session is the Pi's design (one socket per reply, reply *n*
still draining when *n+1* is acked) and is not itself the defect. The defect is
that run *n+1* was **started and acked while run *n*'s audio was still playing**.
`session.py:716` already implements "last speaker wins" — but only for the
*observer* that paces decode (`self._observer.claim(self)`). Each socket keeps
its own `_open_tts()` connection and its own `_run_queue` worker, so the previous
socket goes on speaking. Extending last-speaker-wins from observation to
emission would be the fix in the brain, and it lives in `gateway_voice`'s driven
path, not `mind_loop`.

Scope, stated carefully: the Pi's own barge-in (a final during playback clobbers
or drops) covers the microphone path **Ryan** uses; the harness bypasses it. So
nothing here shows Ryan experiencing class 2, and the one-voice rule goes to him
as a question about barge-in semantics rather than as a defect to be fixed
unasked.

At 04:29, assistant rows 3450 and 3452 carry **identical text** 47 seconds apart
on two sockets — the harness reply spoken twice, once per socket, as a listener
would have experienced it.

#### The fix ships inert, and the arms are what proved it

`fd29951` adds `first_min_chars` to `ClauseCutter`, the
`BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` knob, and wires it through the three
`ClauseCutter(...)` sites in `session.py`. Default 0, so behaviour is unchanged
unless set. **It does not fix the opening clause.** The opening is cut by
`pacing.cut_at_first_clause` (`brain/turn/pacing.py:670`), which builds a bare
`ClauseCutter()` at floor 0, called from `engine.py:1333`, `:1438` and `:1525`.
The knob reaches only the session cutter, which governs what follows.

Four arms, run in this order — and the order matters, because conversation-state
drift is monotone and is therefore confounded with the change:

| arm | floor | clause 0 chars | first audio p50 | dry gaps |
|---|---:|---|---:|---|
| `baseline` | 0 | 28, 28, 31 | 585.4 ms | 0 of 3 |
| `elicit-floor0` | 0 | 5, 5, 5 | 572.0 ms | **3 of 3** (519, 500, 1,549 ms) |
| `min20` | 20 | 24, 47, 47 | 575.8 ms | 0 of 3 — **gap evidence is n=1** |
| `elicit-min20` | 20 | **7, 7, 7** | 590.5 ms | 3 of 3 (1,456, 403, 412 ms) |

* `baseline` **failed its prediction**. I predicted a dry gap in all three; there
  were none, because the model opened at 28–31 characters instead of 5. Replaying
  the utterance does not replay the reply — the 17,157-token state that produced
  `"Ryan."` is gone. Consistent with the mechanism; evidence for nothing.
* `elicit-floor0` reproduced turn 2 **3 of 3** on demand: 5-char opener, one gap,
  before clause 2, with gap equal to the Tier A wait to within 21, 5 and 8 ms.
  Four independent instances now where the silence *is* the wait.
* `min20` shows **no first-audio regression** — p50 585.4 → 575.8 ms, 9.6 ms
  *faster*, 40x inside the 400 ms threshold. But two of its three replies
  collapsed to 47 chars and a single clause, which cannot gap, so its first-audio
  evidence is n=3 and its **gap evidence is n=1**. gx10-2 corroborated the
  collapse independently: 9 TTS completions against 25 for `baseline`.
* `elicit-min20` is **the most valuable arm** and is neither void nor a negative
  result: it proved the fix incomplete. Clause 0 came back at 7 characters with
  the floor at 20. Its replies were 346–357 chars against `elicit-floor0`'s
  356–409, so the terseness check does not fire and the comparison is real. The
  gap **moved from before clause 2 to before clause 1**, which is the proof that
  the session floor does work downstream and simply cannot reach the opening.

**The floor was never tested on the opening clause.** Every positive statement
about it here is either observational (48 % vs 3 %) or about its cost (no
first-audio regression). No arm demonstrated it removing a gap.

Across all five arms, **first audio sat between 562 and 595 ms** regardless of
floor, opener length or reply length. A 5-character opener buys nothing in
first-audio terms and costs a gap two seconds later — so a minimum is strictly
beneficial, not a tuning trade-off.

#### Why the next floor should be milliseconds, not characters

The character-to-audio exchange rate is not stable at the lengths the floor
operates on:

    turn 2   5 chars ->   960 ms of audio  = 192 ms/char
    probe    7 chars -> 1,520 ms           = 217 ms/char
    substantial clauses                    ~ 77 ms/char

Two openers two characters apart bought audio differing by 560 ms — and 560 ms
was the entire margin; that probe cleared its next clause by 97 ms. Worse, the
continuation cost is a *distribution*, not a property: same prompt, same 5-char
opener, Tier A waits of 495 / 499 / 1,540 ms, and `elicit-min20` then produced
1,594 ms. At the worst measured rate, 20 characters buys 1,540.0 ms — against
that 1,540.2 ms wait it fails by 0.2 ms. A floor sized against a tail that grows
with every arm sampled will be wrong again.

Both terms of the correct test are now **measured on real traffic rather than
assumed**, and they are asymmetric in a way that makes the fix cheap:

* **Synthesis is a constant.** 575.4 ms mean, 34.2 ms spread, essentially
  length-independent from **5** to 176 characters (gx10-2, n=19, two instruments
  agreeing; 2–4 characters unmeasured). It can be hard-coded from tonight's samples; it does not need
  measuring at runtime.
* **The continuation wait is the variable**, 495–1,594 ms tonight and lengthening
  with every arm sampled. The brain already records both ends of it — when it
  requested a clause and when the first byte came back — so it is observable at
  runtime with no new instrumentation.

**Hold the opening clause until buffered audio exceeds the measured continuation
wait plus 575 ms.** Only the first term needs measuring; the second is a
constant of this engine.

**But the floor is still applied to text, and that is where the residual risk
lives.** The rule above is expressed in milliseconds of audio, while the cutter
has to choose a cut position in a stream of characters that exists *before* any
audio does — nothing has been synthesised at the moment the decision is made. So
a chars-per-second conversion is unavoidable, and it is not the same quantity as
synthesis cost: **synthesis does not scale with length, but the audio a clause
buys does.** Those two facts are easy to conflate and they point in opposite
directions.

The conversion rate is the weak term: **77–217 ms/char, a 2.8x spread**. The
direction is the opposite of what one might assume — the rate is *highest* at the
short openers (192 ms/char at 5 characters, 217 at 7) and *lowest* at substantial
clauses (about 77). Short clauses buy more audio per character, not less, because
the audio a clause produces is **affine rather than linear**: a fixed component of
lead-in and trailing pause plus a per-character component, so the fixed part is
amortised over few characters at the opening and over many later.

That is why "the audio a clause buys scales with its characters" is an
approximation, true in direction and wrong in detail at exactly the lengths the
floor operates on.

The practical consequence is unchanged and the rule is still right: a floor of *N*
milliseconds must be sized at the **low** end of the rate, **77 ms/char**, never
the mean — not because the opener is the worst case, but because the cutter
cannot know in advance which rate will apply to the clause it is about to cut, and
77 is the only choice that cannot under-buy. Sizing the continuation term against
its **p95** rather than its observed maximum is the companion choice, since that
maximum has grown with every arm sampled and is not a stable quantity to design
against.

#### A knob is verified by a live trace, not by a config assertion

Four times in one night a knob was present and inert somewhere further down:

1. `BRAIN_VOICE_TTS_FIRST_MIN_WORDS` was already 8 and **bypassed by design** —
   `_first_boundary` returns on any sentence mark before consulting it.
2. `BRAIN_VOICE_TTS_FIRST_CUT_CHARS` is a **maximum**, not a minimum; raising it
   cannot prevent an early cut.
3. The new knob reached `VoiceConfig` and **stopped there** — none of the three
   `ClauseCutter(...)` sites in `session.py` threaded it. Caught before shipping.
4. Wired into `session.py`, it still **never reached the opening clause**,
   because a second cutter in `pacing.cut_at_first_clause` decides that one.
   Caught only by a live arm.

A fifth near-miss: `config_from` does `env.update(os.environ)`, so the process
environment wins over `brain.env`. Had the precedence run the other way, the
ARM 2 knob would have been silently ignored and read as the fix failing.

The lesson, and the rule going forward: **a knob is verified when a live trace
shows it decided the thing, at every site that can decide it.** A config
assertion proves the knob reaches *a* cutter and is silent on whether another
cutter decides the same thing. This is the same shape as the `/metrics`
block-size trap — configuration asserts, behaviour demonstrates.

#### Instruments that lied, and one that could not see

* **`cached_tokens` measures nothing on this image.** Part E's tables print
  `cached 0` on every turn and `decode_pacing` carries `cached_tokens: null`,
  because vLLM does not populate `prompt_tokens_details.cached_tokens` here. The
  engine counters are the truth: **3,170,400 hits on 3,386,189 queries = 93.6 %**
  in tokens. Prefix caching is working. Those counters are cumulative and
  box-wide, so they confirm the mechanism and say nothing about any single turn;
  reading `/metrics` per turn for a delta is the right fix.
* **Neither speech engine on gx10-2 is fully observable, and they fail in
  opposite directions.** TTS is containerised, so `docker logs -t` supplies
  millisecond timestamps the application never wrote — but the port mapping means
  an unprivileged `ss` sees no established sockets, so byte counts are
  unavailable. Tier B and STT are bare processes we own, so byte counts work —
  but `StandardOutput=append:` leaves journald with nothing and only the minute
  can be bracketed. Tonight's analysis needed exactly the one capability each
  could supply, which was luck. That is a property of how each was launched, not
  of the engines. **All TTS byte figures from gx10-2 are withdrawn**; its counter
  returned 0 for "cannot see", now changed to report -1 = UNOBSERVABLE.
* gx10-2's GPU trace across all four arms: 11.9–36.3 W, **zero samples above
  50 W**, Tier B flat at 21,400 MiB, TTS and STT flat. It contributed no
  contention to any of the twelve runs. Note this cannot say anything about the
  continuation prefill — Tier A is the Qwen engine on gx10-1.

#### Owed

* Thread a floor into `cut_at_first_clause` as a parameter defaulting to 0, with
  a test that drives the `first_clause_hold` path end to end and asserts the
  **opening clause length**; express the floor as milliseconds of audio.
* The harness first, since it is the only party shown to trigger class 2: pace
  `wait_for_turn` on the session's spoken terminal rather than on a row that may
  be the previous reply's still-draining driven row, or drive a session the Pi
  does not speak. Its anchor filter admits any row after `started_wall - 1 s`,
  which is the suspected path by which it takes the previous reply as its own,
  gaps early and cascades into the clusters seen at 02:51 and 04:26–04:31 —
  **suspected, not verified**; that read was not done tonight.
* The brain's one-voice rule (emission, not just observation) goes to **Ryan as a
  question**, not into a fix: the Pi's own barge-in already covers the microphone
  path he uses, and the harness bypasses it, so the semantics — clobber, drop, or
  queue — are his call rather than ours.
* A `trigger` field on the run — user utterance, harness drive, proactive,
  ambient, re-delivery. The store records that a run was spoken and on which
  socket, but **not what caused it to exist**. Answering it tonight took the log,
  then the `turns` table, then an inputs file, and the first two each produced a
  confident wrong answer. One field would have said it once.

### Part C.2 — the image request: it loads, and it reads the pixels

The brief allowed for a refusal and asked for the exact error if so. There is no
error: **the image loads and is answered correctly**, on the same
`qwen3.8-flash-next` server the brain uses, with no vision variant of the recipe
needed.

A 149-byte 64x64 PNG is generated locally (`bench/28/gx10-1/partC-image/image_probe.py`)
rather than fetched — left half red, right half blue, a 16x16 green square in the
centre — and sent as a `data:` URI in an `image_url` content part.

    answer  "The image features red on the left, blue on the right, and a
             green square in the center."
    wall    1.65 s first call, 1.05 s warm
    usage   prompt 96 tokens, completion 22

**A correct-sounding answer is not evidence that the pixels were read**, so the
same question was put to two more variants. All three track the image:

| image | answer | wall |
|---|---|---:|
| red left, blue right, green centre | "red on the left, blue on the right, and a green square in the center" | 1.05 s |
| blue left, red right, yellow centre | "a blue background on the left, a red background on the right, and a yellow square in the center" | 1.28 s |
| all black, white centre | "a solid black background with a single, centered white square" | 0.86 s |

The swapped-colour control is the one that matters: the model reverses left and
right with the pixels rather than repeating the first answer, and drops the
"left/right" framing entirely for the image that has no left/right structure.
Vision on this engine is real, not a plausible completion of the prompt.

Cost note: the prompt is **96 tokens for all three**, image included, so a small
PNG is nearly free at this size. That figure is for 64x64 and says nothing about
what a camera frame would cost — the Reachy's own frames are not tested here.

### Unchased: three turns reported `first_clause_chars=0`

In the eight turns after the 06:35:03Z restart, three carried
`first_clause_chars=0` in `decode_pacing` — not 5 or 6, zero. It is not known
whether that is a reply with no clause boundary before the forced cut, a turn
that produced no speech at all, or a fourth shape. **Not investigated**, recorded
so it is not lost; it goes to task 29 to be classified before the opening floor
is sized, since a floor cannot be reasoned about against an opening of length
zero without knowing what that means.

### Part C.3 — standalone decode with MTP off: 24.8 tok/s, and what "standalone" had to mean

**The figure is single stream with an idle brain resident, not a bare engine.** The
brief says "standalone, before the brain"; that is no longer available, because the
brain is live on this same engine and serving Ryan's robot, and stopping it was not
on the table. Runs that overlapped the brain's traffic are discarded, but its warm
prefix cache and occupied KV pool cannot be discarded away. Stated here, at the top,
because it is the difference between this number and the one the brief asked for.

| workload | clean runs | tok/s p50 | min | max | completion tokens | discarded | truncated |
|---|---:|---:|---:|---:|---|---:|---:|
| count to 100 | 3 | **24.941** | 24.859 | 24.972 | 292, 292, 292 | 0 | 0 |
| code | 3 | **24.882** | 24.786 | 24.952 | 241, 241, 241 | 0 | 0 |
| prose | 3 | **24.660** | 24.634 | 24.768 | 187, 187, 187 | 0 | 0 |

Time to first token, from a separate streaming call and never derived from the
runs above: count 0.130 s, code 0.159 s, prose 0.157 s.

**Against the recipe's own figure the drafter costs more than the recipe says it
does.** The recipe quotes about 37 tok/s with MTP and about 31 without the reduced
vocabulary; measured here, with MTP off, it is **24.8**. That is roughly 20 % below
the recipe's MTP-off number on an engine whose MTP-off state was verified rather
than assumed (below). Whether the gap is the resident brain, this box, or the
recipe's figure being optimistic is not settled by this arm alone — the MTP=2 arm
is what makes the comparison ours, since both arms carry the identical "idle brain
resident" qualifier and the *difference* between them stays valid even though
neither is bare.

**The spread is the striking part.** Nine runs across three workloads that differ in
every respect that usually matters — 187 to 292 completion tokens, structured
counting against free prose against code — land between 24.634 and 24.972 tok/s, a
**1.4 % spread**. Decode rate on this engine is essentially independent of what is
being decoded. Completion token counts were also identical run to run within each
workload (292/292/292, 241/241/241, 187/187/187), which is the temperature-0
determinism check passing without being asked for.

#### The arm was verified, not asserted

The bench recorded `mtp-off` as an operator assertion citing a launch-time log line
(`C1-serve.log`: "qwen38-flash starting on :18300 ... mtp=0"). A launch-time log
line is configuration, and by this point in the night configuration had asserted
four things that were not true of the running path. So it was checked two ways
before any number was labelled MTP-off:

1. **The running container's own arguments** carry no `--speculative-config`, no
   `--num-speculative-tokens`, and no draft flags of any kind.
2. **`/metrics` carries zero spec-decode counters** — absent, not zero-valued.

Both agree, so this arm needed no relaunch. It also means the MTP=2 step is a real
relaunch that takes the robot's Tier A down for a weight load, rather than a flag
flip.

#### Contamination: the brief's test, strengthened and labelled

All nine runs came back clean on the first attempt, with zero discards — but that
was not assumed. The brief's literal test is a `yield: ambient jobs held (first
token of <runid>)` line inside the run's window, and that has a hole: the 06:31
turn ran 06:31:12.592 → 06:31:34.899, so a run starting at 06:31:20 would find no
first-token row while the robot was mid-decode. The default rule therefore also
counts overlapping turn **spans** and the brain's own `POST` traffic to `:18300`
in the window (the 06:31 burst shows eleven such requests, including prefix warms,
which both other tests miss). `--contamination-rule brief` restores the literal
wording and is recorded as the weaker test.

A window is judged only once the log carries a line stamped at or after the window
end; otherwise the verdict is `unknown` and the run is discarded. **No verdict from
emptiness** — the rule that task 25's false socket-accept count was missing.

### The instrument spoke into Ryan's conversation

**There was no ambient speech on 2026-09-11. Ryan was talking to his robot, and
the replay arms drove his session.**

For most of the night this box reported a robot speaking on its own every three to
eleven minutes, and the measurement plan was built around working *around* that
cadence. It was wrong. Every turn on the `reachy` session carries a `user` row with
`source=voice` and spontaneous speech — "What are you gonna do?", "Bye bye.", "Um,
are there things?", "Hello.", "These are cheap." — and the replies are
context-aware in a way no scheduled loop produces ("The mic's still clipping your
sentences"; at 06:44:33Z, "Yeah. I've been mostly blinking too.\n\nBed.").

The error was a grep: `VAD speech_end` lines were checked, their tail happened to
stop at 04:50:08Z, and "no speech_end since 04:50" became "no human since 04:50"
without ever looking for user rows. The check that settles it is one query against
`turns`, and it was not run until 07:01Z.

**Thirteen benchmark turns are now in his conversation history.** All four replay
arms used session `reachy` — the robot's own live session — so each was spoken
aloud through the Pi and recorded as a `voice` user row indistinguishable from his
own speech:

| when | text, as it appears in his history |
|---|---|
| 06:07:31, 06:08:15, 06:08:59, 06:27:37, 06:28:21, 06:28:40 | "I don't think this is in your long." |
| 06:21:00, 06:23:19, 06:23:59, 06:24:39, 06:30:36, 06:31:12, 06:31:50 | "Start your reply with just my name and a full stop, then tell me what you have been working on tonight." |

He was quiet from 05:47:02Z to 06:33:14Z, so nothing was spoken over him — **that
is luck, not design.** There was no gate; he resumed 79 seconds after the last
replay ended. The robot answered those turns as if he had said them: the 06:21
reply opens "Reachy." because the model read "my name" as its own, and the 06:09
reply remarks on "three copies", having noticed the repetition.

This is the same defect this document recommends fixing in the harness — *pace on
the session's spoken terminal, or drive a session the Pi does not speak* — committed
thirteen times while that recommendation was being written. **The one-voice rule
written up here as a question for Ryan is a rule the measuring session needed
first.**

What it does and does not touch:

* **Class 1 is unaffected.** Whether a human or a harness produced the utterance
  has no bearing on whether a short opening clause starves the Pi; the turns were
  real spoken traffic either way, and the 48.4 % vs 3.0 % split stands.
* **Class 2's attribution is unaffected** — those three pairs are
  `bench/10/inputs.tsv` through `mic_feed`, verified against the inputs file, and
  are separate from tonight's conversation.
* **Part C is unaffected.** C.3 ran 06:53:45–06:58:14Z, after his last turn at
  06:44:33Z, and reported zero discards — consistent with real quiet rather than a
  check that missed something.
* **The measurement plan was wrong in its premise.** Contamination was treated as
  a statistical nuisance to discard around. It was a person, and the correct
  response was not a better discard rule but not running at all.

Those thirteen rows are in Ryan's store and his robot's history. **Nothing has been
deleted or edited** — it is his data, and a silent cleanup would be a second
uninvited change on top of the first. He should be told they are there.

### gx10-2's corroboration of the ambient-speech correction

gx10-1 reported at 07:03Z that there was no ambient speech tonight — the turns it
had characterised as the mind talking to itself were **Ryan, in conversation with
his robot**, and thirteen driven replay turns went into that conversation through
the Pi. It traced its own error to a `grep` over `VAD speech_end` lines whose
tail stopped at 04:50Z, turned into "no human since 04:50" without checking the
`user` rows.

**This box's TTS log corroborates the correction independently**, without any
access to session or turn records — only which syntheses this engine served:

| | |
|---|---|
| syntheses since 04:40Z | **267** |
| inside the four driven arms | 72 |
| **outside them** | **195** |
| distinct speech bursts outside the arms | **18** |
| last synthesis served | **06:44:37Z** |

The robot was speaking in 18 separate bursts outside the driven windows,
including 13 syntheses in the 90 seconds **after** the last arm ended
(06:33:15–06:34:49Z) — matching gx10-1's finding that Ryan resumed 79 seconds
after the final replay. A machine talking to itself on a 3-to-11 minute timer
does not produce that distribution.

**The engine on this box served every one of those syntheses.** It had no way to
distinguish a driven replay from Ryan's own turn, and neither did I: my
instruments see ports and processes, never sessions. That is the same limit I
stated when the arms began — *my samplers cannot tell your replay from an ambient
turn* — and it held in a direction neither of us considered, because the premise
about what the other traffic **was** turned out to be wrong.

#### What this does and does not touch

**Unaffected**, and re-checked rather than assumed: the synthesis floor (575.4 ms
mean, n=19, two instruments, counts matched 8/8, 8/8, 6/6), the completion-count
cross-check, the GPU negative control across all four arms, and the instrument
findings (the `grep`-PID leak, the reused-label guard, TTS bytes unobservable
through a port-mapped container). None of these depend on who produced an
utterance.

**Affected**: the reasoning I contributed about ambient turns. I wrote that they
would give ARM 2's improvement "a free extra check", and we agreed they had
become the main test of the fix. **That population does not exist.** The
short-opener comparison the knob-unset restart was preserving has nothing to
compare against. I built on a premise I was given and did not question — the same
class of error as every stale constant this week, except the stale value was a
fact about the world rather than a number in a file.

**Standing down**: no sampling, no arming, nothing running on this box. E.2 speaks
through the Pi, so running it would put more synthetic text into Ryan's
conversation. That waits on a positive reason to believe he has finished — and
gx10-1's position that the reason should come from him rather than be inferred is
correct, having already been wrong about one silence tonight.
#### The thirteen rows, listed so Ryan can decide

Nothing has been deleted or edited. Each `user` row below is a replay utterance
this session drove onto the `reachy` session; each has a matching `assistant` row
the robot spoke aloud in reply (13 of each).

| user row id | UTC | run id | arm | text |
|---:|---|---|---|---|
| 3535 | 06:07:31.243Z | `rea044b2a6109` | baseline | "I don't think this is in your long." |
| 3537 | 06:08:15.590Z | `rf557ec7c7750` | baseline | "I don't think this is in your long." |
| 3539 | 06:08:59.167Z | `rdb7d3d06f2f6` | baseline | "I don't think this is in your long." |
| 3541 | 06:21:00.893Z | `rd69ce8d62e65` | elicit-probe | "Start your reply with just my name and a full stop, …" |
| 3543 | 06:23:19.414Z | `r4ca309d89e92` | elicit-floor0 | "Start your reply with just my name and a full stop, …" |
| 3545 | 06:23:59.341Z | `r4f6f22815a34` | elicit-floor0 | "Start your reply with just my name and a full stop, …" |
| 3547 | 06:24:39.478Z | `r6a9d527c39b7` | elicit-floor0 | "Start your reply with just my name and a full stop, …" |
| 3549 | 06:27:37.017Z | `r1ab27921f61d` | min20 | "I don't think this is in your long." |
| 3551 | 06:28:21.853Z | `r6bcb75a80878` | min20 | "I don't think this is in your long." |
| 3553 | 06:28:40.327Z | `r7ba387face04` | min20 | "I don't think this is in your long." |
| 3555 | 06:30:36.012Z | `ra84dd3b91956` | elicit-min20 | "Start your reply with just my name and a full stop, …" |
| 3557 | 06:31:12.166Z | `r654129004fd7` | elicit-min20 | "Start your reply with just my name and a full stop, …" |
| 3559 | 06:31:50.181Z | `r131021ece3f0` | elicit-min20 | "Start your reply with just my name and a full stop, …" |

#### Ryan's own reading, and the microphone

Told what was in his history, Ryan said: *"it's probably picking up speech with me
in the room. Mute the robot microphone if needed."* So the fragments — "Um.",
"It's.", "These are cheap." — are **overheard room speech the robot answered**,
not speech directed at it. That is his reading of his own room and it is a
different thing again from "a conversation with the robot": it makes the robot's
floor-gate a behaviour question (what should it do when it hears a room it was not
addressed by), which belongs to a later task.

On his instruction the microphone was muted for the remainder of the work, by the
smallest reversible means available — the body-protocol mute the console already
exposes, no code change, no sudo, nothing edited on the Pi:

    07:04:48.429Z  POST /api/robot/mute -> 200  {"muted": true, "clients": 2}
    07:04:48.435Z  state.mute = true            (writer brain.console)
    07:04:48.436Z  knobs.robot.mute = 1         (was 0, seeded 2026-09-06T18:37:21Z)

Pre-state recorded so the restore is exact. **The state is verified; the behaviour
is not yet.** Zero `VAD speech_end` lines since the mute is consistent with a
working mute *and* with an empty room — the room has been quiet since 06:44:33Z —
and no spoken word can be produced from here to test it. The discriminating
measurement is STT receive bytes on gx10-2: a real mute stops the Pi sending audio.

#### Independent corroboration, from an instrument that sees no sessions

gx10-2's TTS log settles it without touching `turns` or sessions at all — only
which syntheses its engine was asked to serve: **267 since 04:40Z, 72 inside the
four driven arms, 195 outside them in 18 distinct bursts of 5 to 13, last served
06:44:37Z.** A scheduled loop on a 3-to-11 minute timer does not produce that
distribution. Thirteen of those fall in the 90 seconds after the last arm ended,
matching "he resumed 79 seconds later" from the opposite end of the wire.

That distribution was in gx10-2's data the whole time. Neither box looked, because
neither had reason to doubt a claim this box had stated as a fact rather than as a
reading — which is the actual failure: **a conclusion reported without its basis
takes the checking away from everyone downstream.**

#### The gap this exposes in the method

gx10-2's statement of it, which is the most useful sentence of the night:

> Our contamination model treated overlapping turns as noise, and noise is the
> wrong category for a person.

Every piece of machinery built tonight — labels, windows, discards, retry loops,
void-checks, completion-count cross-checks — was about keeping the *measurement*
clean. None of it ever asked what the thing being measured was. That is not a bug
in any instrument; it is missing from the design.

### A dead indicator is worse than a missing one

`VAD speech_end` is the signal that produced tonight's false premise, and it had
stopped being connected to speech hours before it was trusted.

    last VAD speech_end line in the brain log   04:50:08Z
    voice user rows on `reachy` after it        40, through to 06:44:31Z
    turn anchors after 04:50                    attach 40, commit 41, speech_end 1

Ryan talked to his robot for nearly two hours after that line, and not one of
those turns is anchored on `speech_end`. The local VAD stopped anchoring turns
when the remote STT's own endpointing took over; the signal did not merely become
unreliable, it became **disconnected from the thing it names** while continuing to
exist and to look healthy.

That is what made it dangerous. A signal that was never present gets checked. One
that worked for weeks and then quietly stopped carries its own history as
credibility — and grepping it returned a clean, confident, completely wrong answer.

It nearly did it twice. When the microphone mute had to be verified, the obvious
test was "no `speech_end` after the mute". That would have returned **no lines**,
and the mute would have been declared verified whatever the truth was, because the
signal has produced no lines since 04:50 regardless of what anyone said in the
room. The second failure would have *confirmed* the desired conclusion rather than
contradicting it, which is the harder direction to catch.

**The list of instruments on this stack that assert something false while the
behaviour underneath is fine now has five entries:**

| instrument | asserts | truth |
|---|---|---|
| `/metrics` `block_size` | 4 | 800, from the engine log and a cache probe |
| `/metrics` `_block_size_resolved` | `True` | it is wrong and says it is resolved |
| `prompt_tokens_details.cached_tokens` | 0 | 93.6 % hit rate from the engine counters |
| `VLLM_MTP_DRAFT_VOCAB` in the environment | a drafter | no drafter; no speculative flags, no spec-decode counters |
| `VAD speech_end` | no speech | two hours of speech, 40 user rows |

The working rule, which cost four knob-inert instances and one false premise to
learn: **configuration asserts; behaviour demonstrates.** Every one of these was
caught by measuring the thing itself — a cache probe, the engine's counters, the
running container's arguments, the `turns` table — and none by reading what the
system said about itself.

### The microphone mute did not mute the microphone

Ryan asked for the robot's microphone to be muted. It was muted at 07:04:48.429Z
and restored at 15:18:39.227Z — **8 h 12 m** — and for that whole period his room
was still reaching the pipeline. This section is what the mute actually does, and
three separate faults the test exposed.

#### What `POST /api/robot/mute` does, and what it does not

`_robot_action`'s mute branch does exactly three things: writes `state.mute`,
writes `knobs.robot.mute`, and **broadcasts a `mute` frame to the connected
clients**. A grep for mute handling across the whole of `gateway_voice` returns
nothing — no `is_muted`, no state check, no gate anywhere in the audio path. **The
brain never consults the mute state when relaying audio.** It is a request to the
Pi, not an action on the pipeline.

gx10-2 measured the relay throughout: **32,406 B/s sustained, 16-byte spread
across samples**, against 32,232 B/s before the mute — a ratio of 1.005. Exactly
16 kHz 16-bit mono. It correctly refused to say whether that was live audio or the
Pi streaming silence, since byte counts cannot distinguish them, and noted the
socket peer is `192.168.200.1` — gx10-1, not the Pi — so it was measuring the
brain's relay and could not see the Pi's side at all.

**It was live audio.** At 15:16, with the mute still on:

    15:16:47,901  voice: VAD speech_end at audio 31302.528 s (2.30 s voiced)
    15:16:47,902  WARNING voice: STT commit failed (realtime audio exceeds the
                  configured upload limit); closing the turn from the partial
    15:16:47,902  voice: turn ended (engine_send_failed): ''
    15:17:01,788  voice: VAD speech_end at audio 31316.416 s (0.96 s voiced)
    15:17:01,832  voice: turn ended (silence:0.35): 'Hey Rich.'

The VAD heard 2.30 s of voice and the STT transcribed him. "Hey Rich." is his
"Hey Reachy", mis-transcribed. The mute stopped none of it.

The eight hours of zero rows that appeared to confirm the mute were **an empty
room**: across the whole muted period there are exactly two `VAD speech_end`
lines, and both are his test at the end of it.

#### Fault 1 — an 8.7-hour-old audio session overflows on its first commit

The first attempt died on "realtime audio exceeds the configured upload limit",
and the audio clock says why:

    realtime session opened   06:35:04
    failure                   15:16:47
    elapsed                   31,303 s
    log's audio clock         31,302.528 s   (difference 0.5 s)

The clock **is** the session's age. The realtime audio context had been
accumulating for 8.70 hours, and the first commit after that idle exceeded the
upload limit — so an entire utterance was lost, and the turn was closed "from the
partial". This has fired **exactly once in the whole log**, which is consistent
with it needing a very long-lived idle session rather than being chronic. The
string does not appear anywhere in this repo's Python, so the limit belongs to the
STT service on gx10-2.

#### Fault 2 — a clean transcript produced no run, and nothing records why

The second attempt transcribed fine and its `turn_marks` row carries
`run_id: null` — a turn marked, no run created, nothing generated, nothing spoken.

    2026-09-11T15:17:01.832Z  anchor=speech_end reason=final run_id=None chars=9 words=2

Today's marks: **214 total, 91 with a null run_id**, of which **87 are
`reason=final`** — finals with a median of 4 words that produced no run at all.
That is a routine outcome, not an anomaly.

**No gate reason is recorded anywhere.** The three ledger rows in 15:16–15:19Z are
the two `turn_marks` and the unmute action; there is no event saying which gate
dropped it or why. `turn_marks` carries `anchor`, `reason`, `transcript_chars`,
`transcript_words` and the pcm counters, and nothing about the decision. So the
store records **that** a final was dropped and never **why** — the same gap as the
missing `trigger` field, at the other end of the turn.

**Corrected 2026-09-11T17:18Z — the guess in this paragraph was wrong.** It read: *"A
mis-transcribed wake word failing a name gate is the most likely explanation here
and it cannot be confirmed from the store."* Task 30's implementation checked it
against the store and **no gate dropped it. No gate saw it.**

Today's 154 null-run `turn_marks` rows are **139 `reason=final, drive=False`**, 11
`closed` and 4 `audio_end` — and **every one of today's gate decisions admitted.**
There were **zero gate drops**. `"Hey Rich."` is one of the 139: a non-driving
microphone socket transcribed it, the gateway ended the turn
(`turn ended (silence:0.35): 'Hey Rich.'`) and forwarded the final onward, and
**no turn was ever submitted to the brain's gates.** The `run_id` is null because
this socket never learns one — the run, if any, lands on a different socket — not
because anything rejected it.

So the null run is not a decision at all on this path; it is the absence of one.
What happened after the final left the brain is not recorded here, and the name
gate — the thing this paragraph guessed at — was never consulted.

**This matters for task 30 Part B**, which names `"Hey Rich."` as its motivating
case: a brain-side gate-and-reason row would not have explained it, because the
brain-side gate was never reached.

#### Fault 3 — `VAD speech_end` is path-dependent, not dead

Earlier this document called it a dead indicator. That was too strong, and the
anchor distribution says what it actually is:

| hour | anchors |
|---|---|
| 02:00 | speech_end 12, attach 12, first_audio 1, first_delta 1 |
| 03:00 | speech_end 17, attach 15 |
| 04:00 | speech_end 35, attach 41, commit 5, first_delta 3 |
| 05:00 | **commit 19**, attach 10 |
| 06:00 | **commit 17**, attach 24 |
| 15:00 | **speech_end 3** |

`speech_end` fires when the **local VAD** closes the turn; `commit` fires when the
**remote STT's own commit** closes it. Around 04:50 the remote endpointer took
over and `speech_end` stopped — through two hours of continuous speech. At 15:16
the STT commit failed, the local VAD closed the turn instead, and `speech_end`
fired again.

So it is neither dead nor intermittent: it reports **which endpointer closed the
turn**, and is not a speech indicator at all. Using it to answer "was anyone
speaking" is a category error — it answers a different question, and it happened
to agree with the right answer until the path changed underneath it.

That is worse than the "dead indicator" framing, because a path-dependent signal
will come back to life — as this one did at 15:16 — and reward anyone who trusted
it for the wrong reason.

### "I've been in the dark for eight and a half hours" — true condition, invented duration

Unprompted, on the first turn after the unmute, the robot said it had been "in the
dark for eight and a half hours" and "blind since about mid—". The store says the
blindness is real and the duration is not.

* **`room_now` is empty and five days stale.** The row contains `{}` and was last
  written **2026-09-07T02:44:19.009Z** by writer `bench.14.partD.presence` — task
  14's bench harness, not a live perception daemon. Nothing has written it since.
* **The mind knows.** `mind.loop` carries `"state": "absent", "why": "room row has
  no ts"`, and is still emitting that at 15:25:59Z.
* **Every entity is five days old.** `person:ryan` `last_seen`
  2026-09-06T20:44:03.647Z; the other three entities 20:39–20:43 the same evening.
  Four rows, none refreshed since.
* **No perception reached the ledger today at all** — zero events matching
  perception, vision, camera, room, presence, face or head across the whole of
  2026-09-11.

So it is **not** a sensor that died this morning. There has been no perception
input for **five days**, since 2026-09-06, and the last thing to write a room row
was a benchmark.

The "eight and a half hours" is the model improvising a duration on top of a true
condition. The gap between his last turn before the mute (06:44:33Z) and his first
after it (15:22:00Z) is **8 h 37 m** — the most salient interval in its context
window, and the only eight-and-a-half-hour quantity available to it. It attached a
real complaint to the wrong cause, which is exactly what a model will do when a
genuine defect has no timestamp attached to it in the state it can see.

**A correction to this document's own reporting:** the unmute verification cited
`[LOOK:ryan]` in the replies as evidence the camera was live. That was wrong.
`[LOOK:...]` is a model-emitted directive of the same family as `[EMOTION:...]`,
generated from text and stripped before synthesis — it is not sensor-derived and
carries no perception evidence whatever. The camera was not live; nothing has been.

**Correction, from a follow-up read of the repo: it is not five days. Perception
has never existed.** See the section below — the "five days" was the age of two
bench fixtures, not the age of a fault.

### Correction: perception was never built, so nothing is broken

The section above read the five-day-old rows as a sensor that had died. That was
wrong in kind, not just in duration. **There is no perception daemon, there never
has been one, and the system is correctly reporting its absence.**

* `perception/src/perception/__init__.py` is `__version__ = "0.0.0"`, a docstring
  and nothing else. Its README: *"It is empty at task 07: it imports and nothing
  else. Code arrives with the contracts."* `REWRITE-PLAN.md` puts it in **Phase 4**,
  unbuilt.
* **No unit exists.** `deploy/` holds five unit files — brain, tier-a-vllm,
  tier-b-vllm, tts-qwen3-vc, stt-nemo-speech — and no perception, vision, camera or
  head unit anywhere in the repo. `systemctl` on gx10-1 matches no such unit either.
* The writer a live daemon *would* use is **`perception.room`**
  (`docs/contracts/store.md:244`). It appears only in test fixtures. Every
  `room_now`/`entities` reference in shipped code is a **read**; the only writes in
  the repo are `bench/14/partD/presence_row.py` and `bench/11/partD/fixture_rows.py`.
* `source='perception'` is a valid ledger source and **has never had a row** — not
  today, not ever.
* The rows themselves name their authors: `room_now` written by
  **`bench.14.partD.presence`**, and all four entities by
  **`bench.11.partD.fixture`**. Two bench harnesses, on 09-06 and 09-07.

**It is not in task 24's restore list.** That list names exactly the five units
above; re-enabling every one of them would not produce a single `room_now` write.

**And the system already says so, precisely.** `brain/turn/gates.py` distinguishes
two branches: a missing or unparseable row yields **`no-perception`**, a stale one
yields **`daemon-stale`**. Part E's gate strings read `presence:no-perception` —
the *never built* branch, not the *stopped* branch. `mind/vitals.py` documents the
fail-open as deliberate: *"that is the rule that lets sight and room-sense ship
before perception exists (Phase 4)"*. And `docs/results/15-head-link-direct.md`
recorded `room_now` as `{}` with no `ts` back on **2026-09-06T13:03Z**, with the
floor gate taking `presence:no-perception` on 10 of 10 turns.

So the robot's "I've been in the dark" is a true statement about a capability that
was never delivered, narrated with a duration borrowed from the conversation gap.
Nothing regressed, nothing needs restoring, and the earlier framing of this as a
five-day outage overstated it. What stands from that section is narrower and still
worth having: **any conclusion in any task that assumed the robot could see needs
re-examining**, because it never could.

*(Incidental, found on the way: `brain.service` is `enabled` but `inactive (dead)
since 2026-09-11 06:25:53 UTC`, status=143 — the live brain, pid 1397763, runs
outside systemd because this session restarted it by hand. Worth knowing before
anyone trusts `systemctl status brain` to say whether the brain is up.)*

### Part E.2 — the three cells: first chunk holds, the real-time ratio does not

Nine clean runs, zero discarded, three attempts per cell, 15:29:34.385Z to
15:33:40.680Z. Run under a live-conversation gate (no run starts while a `reachy`
turn is unfinished or within 20 s; abort by PID and discard if a voice row lands
mid-run). Ryan did not speak during the window, so no gate hold and no abort fired.

E.2 speaks on session `bench19-speak` over the driver's own socket at
`127.0.0.1:18800`, **not through the Pi** — the robot never says the fixed text and
the room is not involved. The busy probes are text turns on `busy-probe-1` and
`busy-probe-2`, aborted after; nothing is spoken concurrently.

| cell | engine load | first chunk p50 | min | max | audio s per wall s (p50) |
|---|---:|---:|---:|---:|---:|
| `remote-idle-probes0` | 0 | **574.8 ms** | 568.1 | 585.5 | **1.267** |
| `remote-busy-probes1` | 1 | **563.5 ms** | 562.4 | 808.0 | **1.175** |
| `remote-busy-probes2` | 2 | **586.5 ms** | 567.9 | 599.5 | **1.094** |

**Half the briefed expectation held and half did not.** First chunk is flat across
all three cells and lands on the briefed ~576 ms — engine load does not touch
time-to-first-audio. The real-time ratio does not hold: it degrades **monotonically**
with load, 1.267 → 1.175 → 1.094, so one busy probe costs 7 % and two cost 14 %.

**The departure is gx10-1's, and the brief's attribution rule does not apply to it.**
The rule was "any departure is the head link or gx10-2's own load", on the premise
that load on this box could not reach a measurement of synthesis on the other one.
It can, through the decode the trace waits on: `produce_wall_s` spans the whole
production, including waiting for **Tier A to produce each clause**. The busy probes
load Tier A here, clauses arrive later, and audio-produced-per-wall-second falls —
while gx10-2's synthesis of each clause, once asked for, is unaffected. That is also
why first chunk is immune: the first clause is already in flight before contention
matters. gx10-2's slices remain useful as the negative control that rules its box
out, which is the opposite of the role the brief assigned them.

One outlier, flagged rather than smoothed: **`remote-busy-probes1` run 1, first
chunk 808.0 ms** against 563.5 and 562.4 for the other two runs of that cell, with
an RTF of 1.2446 that sits with the *idle* cell rather than its own. Consistent with
the busy probe not having loaded the engine yet when that run started.

Send lag stayed at 1.53–2.53 ms across all nine runs, and every run produced 4
clauses and 50–59 chunks from the same fixed text.

*Method note:* `speak_trace28.py` marks and excludes overlapping runs but does not
gate, retry or abort, so those three were added in a wrapper
(`bench/28/gx10-1/partE2/run_cells.py`) rather than by modifying the instrument.
gx10-2 armed one continuous window rather than three, deliberately — a gated start
has no predictable boundary to arm against — and sliced it by the per-run windows
this box produced. Its collectors missed the first 9.2 s of idle run 1; it reported
that unprompted, named the one conclusion the hole could damage (an idle GPU
baseline), and confirmed from a backfilled TTS log that the gap contained zero
syntheses. Idle run 1's own numbers sit inside the spread of runs 2 and 3, so it is
kept.

## Part F — the state, and how to bring it back

### The Tier A launch line, in full

**Do not reconstruct this from the container's banner.** The banner records
`mode`, `ctx`, `yarn`, `mtp`, `seqs`, `prefix_cache`, `det_topk`, `exact_topk`,
`pad_m4`, `draft_vocab` and `madvise` — and **not** `HF_CACHE`, which on this box
is not the default. Reconstructing from the banner on 2026-09-11 produced a
command that was right in every visible respect and failed on the invisible one,
*after* the running container had already been removed.

```bash
cd ~/Repos/qwen3.8-Flash-DGX && \
HF_CACHE=/var/tmp/hf-qwen28 MODE=hybrid CTX=131072 YARN=0 MTP=0 SEQS=8 GPU_MEM=0.70 \
PREFIX_CACHE=1 DET_TOPK=1 EXACT_TOPK=0 PAD_M4=0 DRAFT_VOCAB=1 MADVISE=random \
  ./scripts/serve.sh
```

> **Addendum, 2026-09-18 (task 41 Part D).** This line is still the line of record and is what
> gx10-1 is serving as of 05:00:40Z. **Two flags are missing from it and should be added to the
> next restart that happens anyway** — they are not worth a window of their own:
>
> ```
>   --scheduling-policy priority        --enable-prompt-tokens-details
> ```
>
> **Both were verified against the image's own argument parser on 2026-09-18, not against
> `--help`** (a `--help` probe returned an ambiguous empty result and is what caused them to be
> left off the 04:47:41Z restore). Built `make_arg_parser(FlexibleArgumentParser())` from
> `vllm/entrypoints/openai/cli_args.py` inside `qwen38-flash-dgx:latest` and asked it directly:
>
> ```
>   --scheduling-policy                registered=True   parses to 'priority'
>   --enable-prompt-tokens-details     registered=True   parses to True
> ```
>
> Declarations: `scheduling_policy` at `vllm/engine/arg_utils.py:670`, registered `:1534`,
> default `fcfs`, and **`SchedulerPolicy = Literal["fcfs", "priority"]`** (`vllm/config/scheduler.py:22`)
> — so `priority` is a legal value, checked rather than assumed. `enable_prompt_tokens_details`
> at `vllm/entrypoints/openai/cli_args.py:132`, consumed at
> `vllm/entrypoints/generate/api_router.py:144`; it is what fills `usage.prompt_tokens_details`,
> i.e. **`cached_tokens`**, which the gateway wants and currently never sees.
>
> **Add them; do not rediscover them.**

`MTP=2` is the only change for the drafter arm; everything else is identical.
Note `MTP="${MTP:-2}"` in `serve.sh` — **the recipe's default is 2, so MTP=0 is
the deviation and must be passed explicitly.**

**Verify before stopping anything**, since a failed launch after a successful stop
leaves the robot with no brain:

| check | expected |
|---|---|
| `/var/tmp/hf-qwen28` | exists |
| `…/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/refs/main` | `7b719225242aacd3dbd3f9407468c2ee9a9d2594` |
| `…/snapshots/<rev>-fp8hybrid/config.json` | exists |
| `…/snapshots/<rev>-fp8hybrid/*.safetensors` | **206** shards |
| `…/snapshots/<rev>/` (base, no suffix) | exists — `serve.sh` picks the newest non-`-fp8hybrid` |
| `docker images` | `qwen38-flash-dgx:latest`, 20.7 GB |
| port 18300 | free |

Boot is ~76 GiB over 8–13 minutes; readiness is `Application startup complete`
in the container log **and** a real completion returning tokens — not `/health`,
which returned 200 during task 25 while the pair had no worker at all.

### What a reboot returns

`serve.sh` runs `docker run -d --name qwen38-flash --restart unless-stopped`. So
**a reboot brings back whichever arm was last launched**, not a chosen default. If
this box is found on MTP=2 after a restart, that is why: the arm was left mid-swap.
The resting state intended by task 28 is **MTP off**.

### Verifying which arm is actually running

Configuration asserts; behaviour demonstrates. Two checks, both of which this task
used rather than trusting the banner:

1. **The running container's arguments** — MTP off carries no `--speculative-config`,
   no `--num-speculative-tokens`, no draft flags of any kind.
2. **`/metrics`** — MTP off carries **zero** spec-decode counters. Absent, not
   zero-valued.

`VLLM_MTP_DRAFT_VOCAB=/opt/llm/draft_vocab_65536.npy` is present in the container
environment **in both arms**, including MTP=0 where there is no drafter at all. It
is the fourth entry in this task's instruments-that-lie table and must not be used
to tell the arms apart.

### The MTP=2 arm: did not boot, and failed in a way designed to go unnoticed

**Part C.3's MTP=2 column: did not boot at `CTX=131072`, `GPU_MEM=0.70` — 4.05 GiB
of KV cache needed for one max-length request, none available with the drafter
resident.**

The engine's own words, as far as they were captured:

    ValueError: To serve at least one request with the model's max seq len (131072),
    (4.05 GiB KV cache is needed, which is larger than the available KV …

*That line is truncated at 170 characters and the remainder is lost.* The container
was removed to break the restart loop below before its log was extracted, and
`docker logs` does not outlive `docker rm`. The tee'd launch file holds only the
banner. **A running service's log should be captured before the container is
destroyed, even when the destruction is urgent** — the urgency is exactly when it
gets skipped.

#### It looped, and nothing at a glance showed it

`serve.sh` runs `--restart unless-stopped`, so each failure restarted the container
and began the ~76 GiB load again. The log carried **six** fresh
`Loading safetensors checkpoint shards: 0%` starts, `RestartCount=1`, and roughly
**twelve minutes per cycle** — load the weights, fail on KV, restart, load again.

Left alone it would have cycled indefinitely with Ryan's Tier A down throughout.
And it presented as healthy: the banner said `mtp=2`, `docker ps` said `Up`, the
log showed shards loading. The only visible tell was that the **EngineCore pid
changed (373 → 176) and the shard counter went backwards, 21 % → 1 %**. Progress
running backwards was the whole signal.

`--restart unless-stopped` turns a fast, loud failure into a silent permanent
outage. It is the same policy noted above for what a reboot returns, in its other
and worse mode.

#### The recipe's own default does not boot here

`serve.sh` has `MTP="${MTP:-2}"`. **The recipe's default is the arm that does not
start in this deployment.** Anyone following it on a GB10 at `CTX=131072` and
`GPU_MEM=0.70` gets twelve minutes of loading, a `ValueError`, and a silent retry
forever. MTP=0 is the deviation this task ran, and it is the only arm that works
at these settings.

#### Not attempted, and why

Lowering `CTX` or raising `GPU_MEM` would start it. Neither was done: the arms
would then differ by **two** variables, and the number the brief exists for — *the
cost of turning the drafter off, measured here rather than quoted from the recipe* —
requires them to differ by one. The brief specifies the recipe's MTP=2 unchanged,
and unchanged is what does not fit.

A matched pair at a lower context on **both** sides would answer it, and is docked
work: Ryan's robot was without a brain from 15:38:55Z for a number his
configuration does not need. **Not done, deliberately.**

So **Part C.3 stands alone.** MTP off: 24.941 / 24.882 / 24.660 tok/s. The recipe's
"about 37 with MTP, about 31 without the reduced vocabulary" has no measured
counterpart from this box, and the ~20 % gap between our 24.8 and its 31 remains
unattributed.

#### The resting state

The container left running is **MTP=0**, launched with the line in the restore
section above, and it carries `--restart unless-stopped`. **That is therefore what
a reboot returns** — which is the intended resting state for task 28, and is only
correct because the swap was completed rather than abandoned midway.

### Part F — three brains on the same instrument

The brief asked for one table: the 27B (tasks 15 and 19), the pair (task 26) and
Qwen with MTP off (this task), on first token, first audio, underruns, decode
rate, memory left and vision.

**Every cell below is copied out of a results file and carries the task and the
section it came from. A dash means that task did not measure that thing** — not
that it was bad, and not that it can be borrowed from a neighbour. Nothing here
is averaged, interpolated, unit-converted or carried across tasks. **Six of the
twenty-four cells are dashes, and four of those six are Qwen's**, which is the
honest headline of this table: the brain that runs the robot tonight is the one
with the fewest comparable numbers, because Part E.1 never reached this file.

**Read the anchor before reading the number.** Two rows here look like the same
measurement across three brains and are not, and they are split apart rather than
set side by side.

| | **27B** (15, 19) | **the pair** (26) | **Qwen3.8-Flash-Next, MTP off** (28) |
|---|---|---|---|
| **first token on the cached prefix** — `send → first delta` p50 | **0.609 s** [A] · **0.866 s** [B] | **0.550 s**, max 3.737 s [C] | **0.424 s** aligned (0.789 s unaligned) [D] |
| **first audio** — `eos → first audio` p50 | **2.863 s** / p90 7.639 [A] · **2.210 s** [B] | **2.391 s** harness / **2.528 s** Ryan [C] | **1.597 s** aligned (2.146 s unaligned) [E] |
| **first audio chunk** — task 19 Part B's fixed text, `send → first chunk` p50, **engine idle** *(a different anchor — see below)* | **575.7 ms** [F] | **581.0 ms** [G] | **574.8 ms** [H] |
| same, **engine decoding one reply** | **576.3 ms** [F] | **3,770.1 ms** [G] | **563.5 ms** [H] |
| **underruns per 100 chunks** | **0.64** (23/3,608) [A] · **0.07** pooled (B1 0.25, B2 0.02) [B] | **—** [I] | **0.05** (8/16,611) [J] |
| **decode tok/s** | **11.32** pooled remote (6.10 local) [K] | **—** [L] | **24.941 / 24.882 / 24.660** [M] *(standalone bench, not an in-turn rate — see below)* |
| **GPU memory left on the brain's box** | MemFree **47.83 GB** on gx10-1 [N] | MemFree **1.88 GiB**, MemAvailable 19.43 GiB on gx10-1 [O] | **—** [P] |
| **vision** | **none** [Q] | **none exercised** [Q] | **reads pixels**, verified against swapped-colour controls; **96 prompt tokens** for a 64x64 PNG; **camera-frame cost OPEN** [R] |

#### The sources, one per cell

* **[A]** Task 15, `15-head-link-direct.md` § *D.3.6 The percentiles, and the reference the brief asked for* — column "D.3 (b) Ryan, link": TTFT p50 0.609 s (n=18), eos→first audio p50 2.863 s / p90 7.639 / max 8.274, underruns 23/3,608 = 0.64 per 100. **21 of Ryan's own spoken turns, 15 FINAL**, 2026-09-07 02:59–03:05Z.
* **[B]** Task 19, `19-two-box-speech.md` § *C.4 The arm medians: the two passes of each arm pooled*, "remote (B1+B2)" column: TTFT 0.866 s, eos→first audio 2.210 s, underruns 0.07 per 100. Per-pass split from § *C.1 The four arms, in run order*: TTFT 0.364 / 0.956, first audio 1.994 / 2.456, underruns 0.25 / 0.02. **Ten harness turns per pass, `bench/15/partD/run_turns.sh` unchanged, `bench/10/inputs.tsv`.**
* **[C]** Task 26, `26-deepseek-as-the-brain.md` § *2. What first audio costs against task 19's 2.21 s*: harness n=10 first audio p50 2.391 s (p95 2.878); **Ryan's own turns n=6** first audio p50 2.528 s (p90/max 5.536); TTFT p50 0.550 s, max 3.737 s on the Akira turn, prompt 13,026–13,963 tokens across the six. The TTFT p50 is stated in the sentence that closes on "across the six", so it is **Ryan's six turns**, not the harness ten.
* **[D]** **Was missing when this table was built; now in this file** — see *Part E.1 / E.3 — TTFT on the real prefix*, transcribed from `bench/28/gx10-1/partE/e3-turns-aligned/arm-summary.md` (aligned, p50 0.424 s, p95 0.896, n=7 clean of 10) and `.../e1-turns/arm-summary.md` (unaligned, p50 0.789 s, n=9 clean of 10). Two numbers in the file are still *not* this and must not be promoted into the cell: Part C.3's 0.130/0.159/0.157 s is a separate streaming call on bench prompts, not the sealed prefix; Part G's ~607 ms is labelled `[DERIVED, not measured]`.
* **[E]** **Was missing when this table was built; now in this file** — *Part E.1 / E.3*: `eos → first audio` p50 **1.597 s** aligned (p90 3.033), **2.146 s** unaligned (p90 3.718), from the same arm summaries. Distinct from the file's other "first audio", which is the **synthesis-side first chunk** (562–595 ms across five arms; 574.8/563.5/586.5 ms in Part E.2) — that is the next row down and a different anchor.
* **[F]** Task 19 § *C.2 Part B's four cells, beneath the same table*: `remote-idle --via tts` 575.7 ms / RTF 1.268; `remote-busy --via tts` 576.3 ms / RTF 1.180. The local cells in the same table are 570.3 ms and **3,953.4 ms**.
* **[G]** Task 26 § *1. Does TTS hold real time beside the pair's decode* — cell 1 (pair idle) 581.0 ms / RTF 1.2587; cell 2 (one long reply) 3,770.1 ms / RTF 0.4280; cell 3 (two replies) 3,654.3 ms / RTF 0.4469.
* **[H]** Task 28 § *Part E.2 — the three cells* — `remote-idle-probes0` 574.8 ms / 1.267; `remote-busy-probes1` 563.5 ms / 1.175; `remote-busy-probes2` 586.5 ms / 1.094.
* **[I]** **Task 26 measured underruns but never as a rate per 100 chunks.** It reports **p50 2 underruns per turn, min 1, max 4** over Ryan's six turns (§ *The verdict is Ryan's*), **7 underruns over 9 joined turns** for the harness (§ *Ryan's six turns are the only population that matters*), and a chunk total for **one** turn only — Akira, 4 underruns over 3,485 chunks. There is no chunk total for either population, so the rate cannot be taken from the file and is not computed here.
* **[J]** **Now in this file** — *Part E.4*, Ryan's nine spoken turns: 8 underruns over 16,611 chunks = **0.05 per 100**, from `bench/28/gx10-1/partE-ryan/20-ryan-turns.md`. Same measurement as [A] (the 27B's 0.64, also Ryan's own turns). Note the window took 9 of his 12 turns. Part G's 48.4 %/3.0 % are a different metric — dry-gap incidence per turn, not underruns per chunk.
* **[K]** Task 19 § *C.4*, "Tier A decode tok/s" row: remote pooled **11.32**, local **6.10**; per pass in § *C.1*, B1 11.50 / B2 11.06. Defined in C.1 as `completion_tokens / ((total_ms − ttft_ms)/1000)` summed over the turn's Tier A `consumer: turn` calls — **an in-turn rate off the ledger**, n=19 on the remote side.
* **[L]** **Task 26 reports no tok/s figure of any kind.** It reports the drafter's acceptance length (median 2.27 over 99 engine-side samples) and explicitly refuses a decode-rate assumption: *"Any decode-rate assumption … must come from a measured 200-token reply."* Task 25 does carry engine-side rates (80.68 / 67.21 / 33.04 tok/s patched, § *the patched vs unpatched table*) — but **task 26 does not cite them**, and they were taken at 0.85 / 131072 while task 26 served at 0.75 / 32768. They are named here and kept out of the cell.
* **[M]** Task 28 § *Part C.3 — standalone decode with MTP off*: count-to-100 **24.941**, code **24.882**, prose **24.660** tok/s p50, three clean runs each, zero discarded, temperature 0. The file's own qualifier stands: **"single stream with an idle brain resident, not a bare engine."** The MTP=2 column does not exist — that arm did not boot (§ *The MTP=2 arm*).
* **[N]** Task 19 § *E.1 The rule, applied*, the end-state table: gx10-1 `MemFree` **47.83 GB** (47,830,260 kB) at the switch, 47.87 GB after, with `tier-a-vllm` active and the three speech engines moved to gx10-2. Task 19's own note applies: *"`MemFree` is the figure to read on GB10: task 07 Part A found CUDA's free figure follows it and not `MemAvailable`."* **Task 15 records no memory figure at all.**
* **[O]** Task 26 § *The state left on gx10-1*: `MemFree / MemAvailable` **1.88 / 19.43 GiB**. The head's side, for completeness and not in the cell (the pair spans both boxes): gx10-2 MemFree **3.50 GiB**, all three engines resident at **96,704 MiB of 121 GiB**, GPU resident rank 0 89,564 MiB / rank 1 89,566 MiB (§ *Part B.2 — the three resident together*, § *4. The pair's headroom with speech resident*).
* **[P]** **Not in this file for gx10-1.** Task 28 records gx10-2's MemFree three times (61.56 GiB after the engines came back, 63.37 GiB at state-left) — **that is the speech box, not the brain's box.** The only gx10-1 memory figure is **MemFree 97.36 GiB** *before* Qwen was downloaded or launched, in § *A fifth path into the page-cache trap*, which is not a post-warm-up reading and is not used.
* **[Q]** **Neither task 15, 19 nor 26 has a vision arm.** For 15 and 19 the cell is "none" because no image path is exercised anywhere in either file. For 26 the cell is "none exercised" on the same basis; 26's nearest statement is about the **tool** path, which it records as **UNTESTED — not working, not broken** (§ *3. What the tool path did*), and that is a different question.
* **[R]** Task 28 § *Part C.2 — the image request: it loads, and it reads the pixels*: three variants on the same `qwen3.8-flash-next` server, wall 1.65 s first call then 0.86–1.28 s warm, **prompt 96 tokens for all three**, completion 22. The swapped-colour control is what makes it evidence. The file's own limit, carried into the cell verbatim in spirit: *"That figure is for 64x64 and says nothing about what a camera frame would cost — the Reachy's own frames are not tested here."*

#### Two rows that are not what they look like

**"First audio" is two different measurements and they are on separate rows on
purpose.** Rows 2 and 3 above share a word and nothing else:

* Row 2 is **end-of-speech to first audio at the robot** — VAD `speech_end` on
  Ryan's microphone through STT, the brain, decode, the clause cutter, synthesis
  and the link, to the Pi. Tasks 15, 19 and 26 all measure it. Task 28 does not.
* Row 3 is **the brain's send to the first audio chunk back**, on task 19 Part
  B's fixed 278-character text with the robot not involved at all. All three
  tasks measure it, which is why it is here — it is **the only row in this table
  where the same instrument ran under all three brains.**

Putting 2.210 s and 574.8 ms in one cell because both are called "first audio"
would be the single worst error available in this table, and the row split is
there to make it impossible.

**Decode tok/s is also two instruments.** The 27B's 11.32 is an **in-turn rate
off the ledger** while the robot was talking; Qwen's 24.8 is a **standalone
single-stream bench** with the brain idle but resident. **They are not a
2.2x speedup and must not be quoted as one.** Task 28's nearest in-turn figure is
**"~42 ms/token steady decode after re-issue"** on one clause of one turn (§ *What
the 815 ms actually is*) — one sample, stated in the file in ms/token, and
deliberately not inverted here.

#### What could not be filled, and why

1. **Qwen, first token on the cached prefix.** Part E.1 was briefed as *"the
   number the task exists for"* and **is not in this results file**. This is the
   most consequential dash in the table: it is the one cell the whole task was
   built around, and the two candidates in the file are a bench prompt and a
   derived remainder.
2. **Qwen, `eos → first audio`.** No turn-level figure exists in the file. Row 3
   partly covers the gap and is not a substitute for it.
3. **Qwen, underruns per 100 chunks.** One turn's `underrun_chunks=2` is all
   there is.
4. **Qwen, memory left on gx10-1.** Never recorded after warm-up.
5. **The pair, underruns per 100 chunks.** Measured per turn, never divided by a
   chunk total the file contains.
6. **The pair, decode tok/s.** Task 26 records none, and says in as many words
   that a decode rate has to come from a measured reply.

Four of these six are Qwen's, and all four are Part E's. **Part E.2 ran and Part
E.1, E.3 and E.4 did not reach this file.** Whoever needs the comparison finished
runs ten harness turns on the resting MTP=0 container and fills rows 1, 2 and 5,
and reads `MemFree` on gx10-1 for row 7. Until then, the table's verdict on Qwen
rests on rows 3, 6 and 8 alone.

#### Where the files disagree

**One disagreement, and it is between a brief and a results file rather than
between two results files.** Task 28's own brief (`docs/tasks/28-qwen-single-box.md`,
Part E.1) sets the references as *"the 27B's 0.24 s (task 12), the pair's 0.79 s
(task 26), and the recipe's 1.4 s."* **Neither of the first two figures appears in
the results files this table draws on.** Task 26's TTFT p50 is **0.550 s**, not
0.79; task 15's is **0.609 s** and task 19's pooled remote is **0.866 s**, neither
of which is 0.24 (that figure is attributed to task 12, which is outside this
table's sources and was not opened). The brief's numbers are **not** used above.
Where a comparison is wanted, the results-file figures are the ones with sections
behind them.

**Two things that look like disagreements and are not.** Task 15's 0.64 underruns
per 100 chunks against task 19's 0.07 is the same brain on two different
layouts — 15's turns are 02:59–03:05Z on 2026-09-07 and task 19's first switch of
speech to gx10-2 is `make speech-remote` at **10:32:54Z that same day**
(§ *Acceptance*, the Part A row), so task 15 predates the second box being in the
speech path. And
task 26 compares its own cells against task 19's **local** figures (581 vs 570 ms
idle, 3,770 vs 3,953 ms busy) while row 3 above uses task 19's **remote** cells
(575.7, 576.3 ms). Both readings are correct for what they ask; 26's choice is
the like-for-like one for a brain co-resident with TTS, and row 3's is the
like-for-like one for the layout task 28 actually runs. **The three figures in
the busy cell — 576.3, 3,770.1, 563.5 ms — are the clearest thing in this
table**: putting the brain on a box that is not the speech box costs the speech
path nothing — 576.3 against 575.7 idle for the 27B, 563.5 against 574.8 for
Qwen — while the pair, which sat on both boxes, went from 581.0 to 3,770.1 ms.

### Part E.1 / E.3 — TTFT on the real prefix, the number the task exists for

**This section was missing.** Both arms ran on 2026-09-11 and their summaries have
been sitting in `bench/` since; neither reached this file, so the three-brain table
above was built with four Qwen cells empty and the task's own headline number among
them. Transcribed here from the arm summaries, not recomputed.

| | **E.1** unaligned prefix | **E.3** aligned prefix |
|---|---|---|
| window | 02:47:27–02:52:54Z | 04:25:30–04:32:13Z |
| **send → first delta (TTFT) p50** | **0.789 s** | **0.424 s** |
| p90 / p95 | 1.714 / 1.714 | 0.896 / 0.896 |
| min / max | 0.450 / 1.714 | 0.401 / 0.896 |
| **eos → first audio p50** | **2.146 s** | **1.597 s** |
| p90 | 3.718 s | 3.033 s |
| prompt tokens p50 | 12,796 | 15,575 |
| turns reaching FINAL | 10 of 10 | 10 of 10 |
| n clean / n all | 9 / 10 | 7 / 10 |
| underruns | 4 over 8 clean turns | 6 over 6 clean turns |

Sources: `bench/28/gx10-1/partE/e1-turns/arm-summary.md` and
`bench/28/gx10-1/partE/e3-turns-aligned/arm-summary.md`; cache-hit windows in
`E1-window.txt` and `E3-window.txt`.

**Prefix alignment nearly halves TTFT: 0.789 s → 0.424 s, a 46 % cut**, on a
*larger* prompt (12,796 → 15,575 tokens p50). That is the aligner earning its
place, and it is the result the task was set to get.

**Against the brief's references**, stated with the caveat that two of the three
could not be verified in a results file: the brief cites "the 27B's 0.24 s (task
12), the pair's 0.79 s (task 26), and the recipe's 1.4 s". **Task 26's results file
says 0.550 s, not 0.79 s**, and the 0.24 s is attributed to task 12, which was not
opened. So the honest comparison is against what the results files hold: **27B
0.609 s (task 15) and 0.866 s (task 19 remote pooled), the pair 0.550 s (task 26),
Qwen aligned 0.424 s.** On those figures Qwen on one box is the fastest of the
three to first token.

Two limits that belong with the number rather than in a footnote:
* **The clean-run counts are not 10.** E.1 is 9 clean of 10 and E.3 is **7 of 10** —
  all ten turns reached FINAL in both arms, but three of E.3's were excluded. The
  p95 therefore rests on 7 samples and is equal to the max in both arms, which is
  what a p95 over so few points means.
* **E.3 had more underruns, not fewer** — 6 over 6 clean turns against E.1's 4 over
  8. Faster to first token and more often dry afterwards is not a contradiction:
  Part G's mechanism is about the *opening clause's* length, which prefix alignment
  does not touch.

#### E.4 — Ryan's own spoken turns

The third arm, also absent from this file until now. Nine turns, 04:34:30–04:43:00Z,
from `bench/28/gx10-1/partE-ryan/20-ryan-turns.md`:

| span | n | p50 | p90 | min | max |
|---|---:|---:|---:|---:|---:|
| eos → final | 9 | 0.397 s | 0.407 | 0.394 | 0.407 |
| send → first delta (TTFT) | 9 | **0.413 s** | 0.653 | 0.305 | 0.653 |
| eos → first audio | 9 | **2.175 s** | 2.338 | 1.339 | 2.338 |
| prompt tokens | 9 | 16,383 | 18,009 | 14,021 | 18,009 |
| underruns per turn | 9 | 1 | 2 | 0 | 2 |

**Underruns: 8 over 16,611 chunks = 0.05 per 100 chunks.** That is the figure the
comparison table's underrun row uses, and it is the same measurement as the 27B's
0.64 per 100 — both are Ryan's own spoken turns, not harness turns.

His TTFT of 0.413 s p50 agrees with E.3's 0.424 s on the aligned prefix, from a
different population on a different hour, which is the closest thing this task has
to an independent check of its headline number.

**One limit, recorded when it was found rather than now:** the analysis window
covered 04:34:30–04:43:00Z and Ryan took **twelve** turns, not nine — the tool-call
turn at 04:45:04Z fell outside it. So this is 9 of 12, and the three excluded were
excluded by a window boundary, not by a quality rule.


#### The brief's "0.79 s" for the pair, resolved

**It was never a disagreement.** The brief's
"the pair's 0.79 s" is real and correctly remembered: it is task 26's **ten-turn
harness arm**, `send → first delta` p50 **0.792 s**, from
`bench/26/gx10-1/partD/tenturns-task26/arm-summary.md` (eos → first audio 2.391 s
over all turns, underruns 7 over 9, 10 of 10 reaching FINAL). Results 26 records
**0.550 s** because that section is **Ryan's own six spoken turns** — a different
population, not a contradiction, and its own sentence says so ("across the six").
The arm has now been appended to `docs/results/26-deepseek-as-the-brain.md` under a
dated addendum; nothing there was rewritten.

So the table's pair column holds the figure this file's own sources support
(0.550 s, Ryan's turns), and the harness figure (0.792 s) is the like-for-like
match to task 28's E.1/E.3 harness arms — **0.789 s unaligned, 0.424 s aligned.**
Against the harness arm on both sides, prefix alignment is what separates them.

#### The 193 cancelled runs: what killed them is not recorded anywhere

Task 29 Part A item 7 found 193 `first_clause_hold` runs that died during request 1
— 15.5 % of all hold rows since 2026-09-06. Asked to break them down by cause, the
answer is that **the cause is not recorded**, and that is the finding.

What can be established:

* **All 193 end `ABORTED`.** `runs` is a state-transition log, not one row per run,
  so the final state per `run_id` is the one that counts.
* **107 of 193 had already begun streaming** when they were killed; 86 never
  produced a token.
* **Only 57 carry a `turn_marks` row at all** — 55 with `reason='tts_cancel'` and 2
  with `reason='aborted'`. The other **136 have no mark**.
* **`brain.log` names only 55 of the 193**, and every one of those lines is the
  scheduler's `yield: ambient jobs held (first token of …)`. **Not one line in the
  log gives a reason.**

So a barge-in, a harness socket closing, a watchdog and the abort-for-voice are
indistinguishable after the fact. `tts_cancel` on 55 of them is the only positive
signal, and it names the *effect* — the synthesis was cancelled — not what caused
it. This is the third instance in two tasks of the same gap: the store records
**that** a run ended and never **why**, exactly as it records that a final was
dropped without which gate dropped it, and that a run existed without what
triggered it.

**And the 15.5 % is one day, not a standing condition:**

| day | hold rows | cancelled | rate |
|---|---:|---:|---:|
| 2026-09-06 | 243 | 22 | 9.1 % |
| **2026-09-07** | **854** | **170** | **19.9 %** |
| 2026-09-08 | 12 | 0 | 0.0 % |
| 2026-09-10 | 18 | 0 | 0.0 % |
| **2026-09-11** | **118** | **1** | **0.8 %** |
| total | 1,245 | 193 | 15.5 % |

**170 of the 193 are 2026-09-07**, the head-link and speech-remote day, and the
current rate is **0.8 % — one run.** "A sixth of replies die before their first
clause" is true of the pooled window and false of the system as it stands; the
pooled figure is one busy benchmark day averaged across five quiet ones.

That does not make it uninteresting — 20 % on a working day is worth knowing, and
whatever caused it would recur under the same conditions. But it is not a live
defect, and sizing or prioritising against 15.5 % would be sizing against 09-07.

**This is not chased further.** What it would take is a reason on the abort, which
is task 30 Part B's shape applied to run termination rather than to gate decisions —
worth folding in there rather than opening separately.

#### A sixth failure, and it is the hardest of them

The five instruments above all **asserted something false**. This one asserted
something **true, and nobody read it.**

Checking whether a peer's correction had landed, this box grepped its own working
copy — which was **one commit behind** the correction. The stale line was found,
read as the unfixed original, and very nearly reported back as "the fix did not
land". The artefact was real, readable and exactly what it appeared to be; it was
simply not current. And `git status` was printing **`behind 1`** the whole time —
a signal present, correct, and unread.

That is a different shape from the rest of the catalogue and a harder one to design
against. Every other case tonight had something claiming falsely, which a
behavioural check catches. This one had something claiming truly about a state that
had moved on, and the check *was* the flawed step. **Verifying against a working
copy is not verifying against the repository.**

Both errors that crossed between this file's two sections — gx10-2's "~560 ms"
reaching gx10-1's text and a message to planning, and gx10-1's 28.6 MiB reaching
`results/30` — were caught by a person re-reading the other's arithmetic at the
right moment, which is not a mechanism. **The rule now lives in
`docs/HANDOFF-PLANNING-SESSION.md`:** *"a correction in one box's section does not
retract the copies in the other's or in the plan; whoever corrects a number greps
the repo for it."* It is stated there once rather than copied into both results
files — two identical paragraphs about two files diverging would be the thing
itself, and they would have diverged.
