# Task 30 results: the first word of the morning, the gate's reason, and one voice

Brief: `docs/tasks/30-voice-gateway-morning-faults.md`. Raw under `bench/30/`.


## gx10-2 (the speech box)

### Part A.1 — the STT upload limit: what it measures, its value, and whether it can be reset

Read-only. Nothing on gx10-2 was changed, started, stopped or reconfigured.

**What it is.** A single HTTP request-body cap that is *also* applied to the
cumulative audio of a realtime WebSocket session. The service's own
documentation says so in one sentence, and it is the whole answer to the
question the brief asks:

> `nemo-speech-0.1.0-linux-aarch64-cuda13/share/doc/nemo-speech/docs/server.md:179-180`
> "Uploads are capped at 512 MiB by default (`--max-upload-mb`); the same limit
> applies to **cumulative audio on a realtime WebSocket stream**."

So: **cumulative session audio, not the audio since the last commit and not the
buffered audio.** The unit is bytes of received PCM, expressed in MiB.

**Its value here is the built-in default, 512 MiB, and nothing overrides it.**

| where an override could live | state |
|---|---|
| `ExecStart` in `stt-nemo-speech.service` | no `--max-upload-mb` (unit line 387-394) |
| running process argv | no `--max-upload-mb` (`/proc/766641/cmdline`, 13 args) |
| `deploy/gx10-2/box.env` | not present |
| `~/.config/hexapod/speech-box.env` | not present (five key variables only) |
| a YAML config (`http.max-upload-mb`) | no config file exists at any default path |

The flag's own help text is `--max-upload-mb N   Maximum request body (default: 512)`
and the server table at `server.md:89` gives `--max-upload-mb / http.max-upload-mb, 512, request-body limit`.

**The arithmetic, at 16 kHz mono PCM16 (32,000 bytes/s):**

| reading of "512" | bytes | continuous audio before the cap |
|---|---|---|
| 512 MiB (what `server.md` says) | 536,870,912 | **16,777.2 s = 4 h 39 m 37 s** |
| 512 MB decimal (if the flag name is literal) | 512,000,000 | 16,000.0 s = 4 h 26 m 40 s |

Both readings are in the document; `server.md` says MiB and the flag is named
`-mb`, so treat **4 h 27 m** as the safe floor for any threshold chosen on the
gateway side, not 4 h 40 m.

**Whether a per-session reset exists: no.** The realtime event vocabulary in the
binary is exactly eleven strings, and none of them resets a session counter:

    session.created   session.update   session.updated
    input_audio_buffer.append   .commit   .committed   .clear   .cleared
    conversation.item.input_audio_transcription.delta   .completed
    response.cancel

`input_audio_buffer.clear` and `response.cancel` are documented at `api.md:70-71`
as discarding **buffered** audio — the same distinction the limit does not use.
There is no `session.reset`, no `session.close`, and no HTTP route that resets a
live session. **The only way to return the cumulative counter to zero is to
close the WebSocket and open a new one.**

That is also the shipped reference client's own lifecycle. The playground
JavaScript embedded in the binary closes the socket the moment the server
acknowledges the commit:

    else if(m.type==='input_audio_buffer.committed'){socket.close()}

One socket per utterance is what the vendor's own client does.

**The enforcement point: `commit`, settled from gx10-1's timeline.** I could not
read it here — the realtime path is in a statically linked binary with no
exported symbols for it, and I did not open a session against the live engine to
find out. gx10-1 answered it from its own ledger without needing either:

| moment | cumulative audio | what happened |
|---|---|---|
| 06:44:33Z, last commit before the gap | 28.6 MiB, 0.06x the cap | fine |
| 11:14:41Z, 16,777 s of stream | 512 MiB, exactly the cap | **nothing** |
| 15:16:47Z, Ryan's first utterance | 955.3 MiB, 1.87x the cap | failed immediately |

Zero turns of any session and zero voice-path turn-end lines between 06:44:34Z
and 15:16:00Z. The cap was crossed at 11:14:41Z and the service said nothing,
because nothing was committed; the very next commit failed. Enforcement on
`append` would have errored at 11:14:41Z. So it is at `commit` — or surfaces
only there, which is the same thing for the fix.

**The consequence is worse than "the error is not a prompt signal".** The delay
between crossing the cap and reporting it is not latency; it is *exactly the
idle gap*. The fault is silent for as long as nobody speaks and then lands on
the first person who does. It had been over the limit for four hours when it
took Ryan's first utterance of the day.

(gx10-1's figures above are computed at 512 MiB, the *generous* reading of the
ambiguity — which is the one that makes the silent window longer. The 512 MB
reading crosses it earlier still, at 11:01:44Z, lengthening the silent window. Both readings
agree.)

**There is no server-side record of this fault on gx10-2 and there will not be
one.** `stt-nemo-speech.log` is 45 lines, all of them startup: model load,
fadvise, MemFree, listen address. There are no timestamps and no per-session or
per-request lines, because `--access-log` is off — and turning it on would not
help, since it logs *completed HTTP requests* and a realtime session is a
WebSocket upgrade. The whole evidence trail for Part A lives on gx10-1. Anyone
looking here for the 15:16Z failure will find nothing, which is worth knowing
before someone spends time looking.

**Out of scope, found while reading, flagged not fixed.** The STT API key is
passed as `--api-key <value>` in argv, so it is readable by any local account
in `/proc/<pid>/cmdline` (mode 444, `/proc` mounted without `hidepid`). Task 22
recorded the mechanism and why it is unavoidable — NeMo-Speech.cpp has no
environment variable for its key — but not this consequence. Tier B has no such
flag (vLLM reads `VLLM_API_KEY` from the environment). No change made; the key
is not reproduced anywhere in this repo or these notes.

