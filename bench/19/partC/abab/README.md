# Task 19 Part C: the ten turns on each arm, twice each, ABAB

The brief: *"The ten harness turns of `bench/15/partD/run_turns.sh`, unchanged,
on each arm, twice each in ABAB order so that drift is visible. The table is
task 15 D.3's: eos to final, TTFT, eos to first audio, first clause to audio,
total, underruns per 100 chunks, `behind` as a share of the reply's wall,
prompt and cached tokens, hold seconds. Add per arm: Tier A's decode rate from
the ledger, GPU power at 1 Hz on this box, and the STT path's own first-partial
and final latency, since on the remote arm the microphone stream crosses the
Wi-Fi hop upstream."*

**A** is the local arm (this box's STT, TTS and Tier B). **B** is the remote arm
(`gx10-2`'s, at `10.0.0.46`). Tier A is on this box in both.

## The sequence, exactly

Run these in this order, one line at a time, and wait for each to finish. The
`make` lines are yours; the `run_arm.sh` lines take about **15 minutes** each
(ten turns is ~7 min, then a 90 s wait for the Pi's playback to drain, the
journal, and the post-processing).

```bash
make speech-local                                   #  ~5 min: starts Tier B, TTS, STT here
bash bench/19/partC/abab/run_arm.sh local  A1       # ~15 min

make speech-remote                                  #  ~1 min: stops the local three, restarts the brain
bash bench/19/partC/abab/run_arm.sh remote B1       # ~15 min   <- ask for the window first

make speech-local                                   #  ~5 min
bash bench/19/partC/abab/run_arm.sh local  A2       # ~15 min

make speech-remote                                  #  ~1 min
bash bench/19/partC/abab/run_arm.sh remote B2       # ~15 min   <- ask for the window first

make speech-local                                   #  the end state, unless Part E says otherwise

uv run python bench/19/partC/abab/abab.py --out bench/19/partC/abab/abab.md
```

About **1 h 45 min** end to end. Not inside the nightly window (01:45–04:45
local), and not while anything else is measuring: `run_arm.sh`'s preflight
prints `pgrep -af "mic_feed|gpu_sample|speak_trace|loadgen"` so you can see.

### The ~5 minutes per switch, and which direction costs it

`make speech-local` is the slow one. `deploy/speech-arm.sh local` starts
`tier-b-vllm`, then `tts-qwen3-vc`, then `stt-nemo-speech`, **each gated on the
previous one's `/health`** before the next `start` is issued — sequential engine
start is a requirement on this box, not a preference
(`docs/results/05-tts-bakeoff.md`), and every one of the three is a cold start
that loads weights. Budget five minutes and let the script's own barriers tell
you when it is done; it prints the brain's `/health` and all four engines at the
end. `make speech-remote` only *stops* the three (reverse chain order) and
restarts the brain, so it is a minute or less — but the brain's readiness
barrier then probes `gx10-2`, and if that box's engines are not up the restart
waits on them, so check `bench/17`'s addresses answer before you switch.

Do not start a slot until the switch has finished. `run_arm.sh` will refuse
anyway: it reads the three URL keys out of `~/.config/hexapod/brain.env` and
exits 3 if they do not name the arm you asked for. It never switches the arm
itself and never touches a unit.

### Before each **remote** run: ask for the window

The brief: *"Ask the planning session for the window before each remote run;
`gx10-2`'s worker logs its own GPU and engine lines for the same window and
those numbers are reported with its box named."* So before `B1` and before
`B2`: get the window, and afterwards hand back the `window: ... .. ...` line
that `run_arm.sh` prints (it is also in `runs/<label>/99-after.txt`).

## What each script does

| file | what it is |
|---|---|
| `run_arm.sh <local\|remote> <A1\|B1\|A2\|B2>` | one slot, end to end. `--dry-run` prints every command and changes nothing. |
| `tier_sample.sh` | 1 Hz Tier A **and** Tier B `running`/`waiting`, Tier B at the arm's own address. Started and stopped by `run_arm.sh`. |
| `extras.py` | the three columns task 19 adds, for one arm: Tier A's decode rate off the ledger, GPU power at 1 Hz, the STT path's first-partial and final latency. Writes `extras.md` and `extras.json`. |
| `abab.py` | the four arms side by side, the drift (A1 vs A2, B1 vs B2) and the arm medians. `--dry-run` lists the files it would read. |
| `runs/<slot>-<arm>/` | everything one slot produced. |

Everything else in the table is task 15's own post-processing, unchanged and
re-used: `bench/12/partE/arm_summary.py` (the D.3 per-turn table, the tokens,
the hold), `bench/12/partE/pacing_rows.py`, `bench/14/partD/yield_rows.py`,
`bench/14/partD/arm_extras.py` (underruns per 100 chunks, GPU power, first
clause → first audio) and `bench/10/pi_summary.py` (the Pi journal, masked).

## The one thing to know about the output directory

`bench/15/partD/run_turns.sh` is run **unchanged**, and it hard-codes its own
output directory:

```sh
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="$REPO/bench/15/partD/turns"
```

No argument, no environment override — its only parameter is the label. Run as
it is, it would overwrite task 15 D.3's arm and *append* to that arm's
`gpu.csv` (`bench/05/gpu_sample.sh` appends). So `run_arm.sh` moves
`bench/15/partD/turns` aside to `bench/15/partD/turns.task19-abab-stash`, puts a
**symlink** there pointing at `runs/<label>/`, runs the ten turns, and then
restores task 15's directory — through a trap, so an interrupt restores it too.
`mkdir -p` through a symlink to a directory succeeds, which is why the
unchanged script lands its artefacts in this task's directory instead.

If a run ever dies between the swap and the restore, the next one refuses to
start and says so. Put it back by hand:

```bash
rm bench/15/partD/turns && mv bench/15/partD/turns.task19-abab-stash bench/15/partD/turns
```

`bench/15/partD/turns` must end as a directory containing task 15's
`measure.md`; `run_arm.sh` checks that and prints the verdict, and
`runs/<label>/99-after.txt` records it.

## The STT columns: what exists, and what does not

The brief asks for "the STT path's own first-partial and final latency". There
is no per-request STT row anywhere: `brain/src/brain/gateway_voice/stt.py`
writes nothing to the ledger. Two sources exist and they measure different
things, so `extras.py` reports both.

**The harness's side** — `feed.jsonl`, written by `bench/10/mic_feed.py`, which
holds both ends of the socket:

| column | how | what it includes |
|---|---|---|
| `STT first partial s` | `partials[0].wall − feed_start_wall` | first microphone frame out → first partial back: harness → brain → STT engine → back. **On the remote arm this crosses the Wi-Fi hop.** |
| `STT final s` | `final_wall − eos_wall` (`eos_to_final_s`) | end of the utterance's speech → the `final` frame, same clock. |

**The gateway's side** — the `turn_marks` ledger row
(`brain/src/brain/gateway_voice/marks.py`, `source='gateway'`,
`event='turn_marks'`, the drive row), anchored on the VAD's `speech_end`:

| column | in the row | note |
|---|---|---|
| `eos → first partial` | `chain.eos_to_first_partial_ms` | **negative, and not a latency.** Partials arrive while the speaker is still talking, so it says how far *before* end of speech the first one landed (−1.4 s to −4.6 s in task 15's arm). Nothing records when the audio behind that partial was sent, so the gateway side cannot produce an audio→partial latency at all. `extras.py` prints it sign-flipped as `eos − first partial`. |
| `eos → commit` | `chain.eos_to_commit_ms` | the endpointer's own hold, 352 ms in every task 15 row (`min_silence_s` 0.35 s). Constant; it is not the engine. |
| `eos → final` | `chain.eos_to_final_ms` | 393–480 ms in task 15's arm. |
| **`commit → final`** | `eos_to_final_ms − eos_to_commit_ms`, computed here | 41–128 ms in task 15's arm. **This is the STT engine's own round trip after the endpointer decided, and on the remote arm it is the leg that crosses the LAN and nothing else** — the cleanest upstream Wi-Fi number Part C has. |

Two cautions the tables carry themselves. The gateway columns exist only for
turns whose row is anchored on `speech_end` (5 of 10 in task 15's arm; the rest
anchor on `first_delta` or `commit` and carry no `final` mark). And the
harness's `STT final s` goes **negative** on a turn whose final landed before
the harness finished sending — read the gateway columns for those.

## The other added columns

* **Tier A's decode rate**, per turn, off the ledger: every call writes a
  `model_gateway` row with `ttft_ms`, `total_ms` and `completion_tokens`
  (`brain/gateway/ledger.py`), and a turn's calls carry
  `tags {consumer: turn, run_id: ..., burst: ...}`
  (`brain/turn/engine.py`), so `completion_tokens / ((total_ms − ttft_ms)/1000)`
  joins straight to `run_ids.txt`. A `first_clause_hold` turn makes two calls
  and the first is aborted with no tokens; it is counted in `aborted bursts`
  rather than dropped. This is **not** `arm_summary.py`'s `tok/s`, which is
  tokens over the whole wall.
* **GPU power at 1 Hz on this box**: `bench/05/gpu_sample.sh` over the whole
  slot (`gpu-arm.csv`, wider than the `gpu.csv` `run_turns.sh` starts for
  itself), p50/p90/max, with the throttle-reason counts beside them.
* **Tier A and Tier B `running`/`waiting`** at 1 Hz (`tiers.csv`), Tier B at the
  arm's own address, with curl's own round trip to each poll — which on the
  remote arm is a free reading of the hop.

## Where the big files go

CLAUDE.md: nothing over 5 MB under `bench/`. `run_arm.sh` **moves** each slot's
`store-snapshot.sqlite` (~23 MB) — and the Pi journal if it passes 5 MB — to
`~/bench-archive/19/partC/<label>-...`, and records the path and sha256 in
`runs/<label>/90-archived.txt`. Nothing is deleted. `extras.py` finds the
snapshot there on its own if it is re-run later, or takes `--store`.

## Checks that were run on these scripts

`bash -n` on both shell scripts, `py_compile` on both Python ones,
`uv run ruff check bench/19/partC/abab` clean, `run_arm.sh --dry-run` for both
arms, and `extras.py` + `abab.py` end to end against task 15 D.3's own arm
(`bench/15/partD/turns` with its archived snapshot) as a fixture — the GPU
numbers it produced there match `bench/15/partD/turns/arm-extras.md` exactly
(power p50 36.62 W, p90 54.81 W).
