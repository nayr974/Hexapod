# Results 87: is the missing last word the model or the settings? (gx10-2)

Box **gx10-2**, 2026-09-24. Results 82 found that in **4 of 12** utterances the
accumulated partials end one word short and that word arrives only with the
`completed` event — replicated there on a targeted re-run. This task asks
whether that is the recogniser itself or the live streaming settings
(chunk 0.16, right context 1).

## The arms exist — checked before any window was asked for

`deploy/stt-nemo-speech.service:247` records `chunk_size 0.16` and
`rnnt_right_context 1` as **tarball defaults, not flags the live unit sets**, so
whether they could be overridden at all had to be established first. Tested with
no GPU, by running `serve` against a nonexistent model path: an unknown key
exits **2** at argument parsing, a valid key reaches model validation and exits
**3**.

| key | result |
|---|---|
| `--asr.streaming.chunk_size` | **accepted** (default 0.16) |
| `--asr.streaming.rnnt_right_context` | **accepted** (default 1) |
| `--asr.endpointing.enable` | **accepted** (false in the live unit) |

Rejected as unknown options: `asr.chunk_size`, `asr.right_context`,
`asr.rnnt.right_context`, `asr.encoder.chunk_size`, `asr.encoder.right_context`,
`asr.decoding.chunk_size`, `asr.stream.chunk_size`, `asr.chunk`,
`asr.streaming.right_context`, `asr.streaming.left_context`,
`asr.streaming.chunk_size_full`, `asr.streaming.enabled`,
`asr.streaming.context`, `asr.streaming.right`, `asr.streaming.step`,
`asr.streaming.center`. So `asr.streaming.*` is the namespace and those two are
its reachable keys.

**And the server states its own applied config at startup**, which is how each
arm is checked to have taken effect rather than merely parsed:

```
[asr] mode=streaming head=rnnt left=70 center=1 right=1 attention=72
      encoder-frames step=160ms
```

At the control that matches the unit's documented defaults exactly.

## The stand-in

`127.0.0.1:18802`, same binary
(`nemo-speech-0.1.0-linux-aarch64-cuda13`), same ASR model revision
`ebe59e5a817142986528bbbee5dba8db7b38ed50`, same diarizer, same
`--asr.batching.enabled=false` as the live unit. **The key is never handled by
the bench** — `--config <yaml>` is passed exactly as the unit does, so the
server reads it from the file itself. GPU sampled before and after; stopped by
PID. The live STT on `:18801` was untouched throughout.

Cost: **1,252 MiB** while up, released fully on stop.

## Arm 1 — the control, 2026-09-24 04:50:52Z

`rnnt_right_context=1`, `chunk_size=0.16`, `endpointing.enable=false` — the live
settings, on the stand-in.

```
missing-last-word  4/12   (u01, u03, u09, u10)
commit_to_final    ~41 ms (one outlier at 72.1)
WER                0.000  on all twelve
```

**The effect reproduces exactly, and on the same four utterances.** Results 82
found `u01`, `u03`, `u09`, `u10` on the *live* service, twice. The stand-in,
a separate process on a separate port, gives the identical set.

That settles two things:

- **It is not an artefact of the live service**, its uptime, or anything about
  the box's state at the time.
- **It is deterministic per utterance**, not a sampling of a random 1-in-3. The
  same four fail and the same eight succeed, across three runs now and two
  processes.

`commit_to_final` at ~41 ms also reproduces results 82's 41.0 and 40.9, from a
third independent run.

### The ground-truth clip's partial lag, and why it is not the lag for speech

Against **known** word ends on the constructed clip (three words separated by
exactly 600 ms of digital silence), the partial lags were:

```
182.0   401.8   1041.0   1142.5   1302.9   ms
```

This is the first honest partial-lag figure on this box — results 82's B.5
attempt was retracted because it measured against the ASR's own word times,
which run +90 to +300 ms late.

**But it must not be read as the lag for natural speech.** The clip's 600 ms
silences are exactly the context the recogniser would otherwise get from the
following word, so emission is plausibly delayed by the construction that makes
the clock trustworthy. The figure bounds the lag at **far more than the ~100 ms
I retracted**, and that is all it establishes; a lag for continuous speech needs
an instrument this box does not have.

## Arms 2 and 3 — right context 2 and 0

Both in one window, 04:59:45Z and 05:02:41Z, everything else at control.

**Each override was verified APPLIED, not merely accepted.** The server prints
its streaming config when the recogniser is created (on the first request, not
at startup), so each arm was warmed with one short utterance and the line read
before the arm was trusted:

| arm | startup line | |
|---|---|---|
| rc0 | `left=70 center=1 right=0 attention=71 step=80ms` | applied |
| rc1 (control) | `left=70 center=1 right=1 attention=72 step=160ms` | applied |
| rc2 | `left=70 center=1 right=2 attention=73 step=240ms` | applied |

### The result: right context barely matters

| arm | missing last word | which |
|---|---|---|
| right context **0** | **4 / 12** | u01, u03, u09, u10 |
| right context **1** (control, = live) | **4 / 12** | u01, u03, u09, u10 |
| right context **2** | **3 / 12** | u01, u03, u09 |

**`u01`, `u03` and `u09` fail at every right context tested.** That is the hard
core, and it did not move. Doubling the right context recovered exactly one
utterance, `u10`; halving it to zero changed nothing at all against the control,
not one utterance either way.

WER stayed **0.000 on all twelve in all three arms**, and `commit_to_final`
stayed ~41 ms throughout.

**So the missing last word is substantially the model, not the live right-context
setting.** A setting that moves 1 of 12 at double the lookahead, and 0 of 12 at
none, is not the cause of an effect that hits 4.

### What the step size revealed, which matters for arm 4

`step` tracked `right` exactly — 80, 160, 240 ms for right 0, 1, 2 — i.e.
**`step = (center + right) × 80 ms`**, while `chunk_size` sat at 0.16 in all
three arms and changed nothing visible. So `chunk_size` may well be **inert on
this build**, and arm 4 must read the startup line before its numbers are
believed: if `step` stays 160 ms with `chunk_size=0.08`, the arm is measuring
nothing.

`full_text_to_commit_ms` did scale with the step, as it should: the values
roughly doubled from rc0/rc1 to rc2 (60→220 ms on several utterances), which is
the lookahead being paid for.

### The 1 Hz record beside these arms

| arm | samples | Tier B busy | GPU util max | pressure |
|---|---|---|---|---|
| rc2 | 154 | 11 (7.1 %) | 96 % | 0.00 |
| rc0 | 153 | 8 (5.2 %) | 96 % | 0.00 |

Both ran with Tier B mostly idle and no memory pressure, so neither arm's
figures are contention artefacts.

## Next

Right context is largely excluded. Remaining: **chunk 0.08** (with the startup
line read first, since `chunk_size` may be inert) and **endpointing on**. Each
needs its own window.

## Provenance

`bench/87/gx10-2/`: `standin.py`, `run_arm.py`, `build_ground_truth.py`,
`gt-index.json`, `arm-rc1-control.json`. Utterances are results 82's twelve
(`bench/82/gx10-2/B1-index.json`); the fixture is
`~/bench-archive/87/gt-alpha-bravo-charlie.wav`, sha256 `c3dfed358f87…`.
