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
