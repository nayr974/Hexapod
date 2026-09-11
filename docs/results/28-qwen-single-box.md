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
> below it, at ~238 ms. **The floor starts at two characters, not twenty.** See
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

#### The synthesis floor, measured properly — and it starts at two characters

Cross-checking gx10-1's per-clause `synthesis_ms` against this box's TTS POST
completions for the three controlled `elicit-floor0` runs.

**First, the precondition**: completion counts match **8/8, 8/8, 6/6** per run —
its clause counts against my POST counts, two boxes, no coordination. A log that
silently dropped syntheses would have produced a perfectly plausible floor from a
biased sample, so this had to be checked before quoting any number from it. It
had not been.

| | |
|---|---|
| clauses of 2+ chars, n=19, **5 to 176 chars (35× range)** | **560.9 – 595.1 ms**, mean **575.4**, spread 34.2 |
| 1-character clauses only | 237.2 / 242.6 / 233.8 ms |

**The floor starts at two characters, not twenty.** A 5-char clause takes
562–595 ms; a 10-char clause 565.2 ms. Both sit squarely in the band. Earlier
entries here said "~560 ms for anything of substance" with an implied threshold
near 20 characters — that was wrong, and it is superseded by this.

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
carrying real text, including the one that failed — the 240.6 ms is the
degenerate single-character case and should never be quoted as the low end of a
range. **The only anomalous term is the 815.6 ms wait**, and the audible silence
computed from the audio budget at 24 kHz/16-bit mono is 815.3 ms. The silence
*is* the wait, to 0.4 ms.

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

Both terms of the correct test are already observable at runtime: the brain knows
when it requested a clause and when the first byte came back, and the synthesis
floor is ~560 ms and flat. **Hold the opening until buffered audio exceeds
measured decode plus one synthesis.**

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
