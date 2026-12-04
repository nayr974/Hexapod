# 777: both listens are told the names (step 0, the measurement)

Brief 777 (planning, Ryan's word), personality.md 2.5. Ryan: "can we improve the
quality of the streaming model, or speed of either?" and "\"Hey Robot\" just came
as \"A Robot\"" (2026-12-04 04:47:55Z: first listen "Hey Robot.", second "A robot?").

**Verdict.** Word boosting does nothing on either live model. Every arm (boost 0,
5, 10, 20) gave byte-identical text on both models, on all 98 clips. The second
listen's model (Parakeet TDT) ignores `speech_contexts` by design. The streaming
GGUF has no embedded SentencePiece tokenizer, so the server turns boosting off.
No arm invents a name, so nothing blocks step 1. Step 1 lands the plumbing (the
phrases on both requests, a console setting, the row keys) at default 5, the
server's RNNT clamp. It changes no transcript until the streaming GGUF is
reconverted with its tokenizer. The pre-roll arm (section 4) does not bring back
"Hey Robot" or "Sleepy" at 0.65 s or at 0.5 s.

## 1. Setup

- Box: gx10-2. Binary: `nemo-speech 0.1.0` (`.../nemo-speech-0.1.0-linux-aarch64-cuda13/bin/nemo-speech --version`).
- Stand-in: `systemd-run --user --unit=stt777-standin --collect ... serve --host 127.0.0.1 --port 18877|18878 --no-ui --device cuda:0`,
  one model at a time, without `--api-key`. Each GGUF comes from the live unit's argv
  (`/proc/<MainPID>/cmdline` of `stt-second-pass.service` and `stt-nemo-speech.service`; the `--config` file was not read):
  - second listen: `parakeet-tdt-0.6b-v2.q8_0.gguf` (port 18877);
  - streaming: `nemotron-speech-streaming-en-0.6b.q8_0.gguf` with `--asr.batching.enabled=false`
    as live, but without the diarizer, which plays no part in text (port 18878).
- MemAvailable read from `/proc/meminfo`: 49.6 GiB before, 48.4 GiB with the stand-in up, so above the 24 GiB floor.
- Every request went through `tools/benchguard.py` from `origin/review/benchguard`
  (loaded by path). The guard refused 10 starts while he was talking; the run that
  went through started with his last turn 635 s old (`bench/777/bench777.py`).
  Nothing stopped mid-run.
- Clips: 149 WAVs (16 kHz mono s16) copied from gx10-1 in one stream
  (`ssh ryan@192.168.88.1 bash -s < remote_cmd.txt`, `tar cf -` of the named files).
  All 149 were deleted by exact path afterwards; none is committed.

## 2. The clip sets (`bench/777/lists.py`, `select.py`, `q3.py`, `q4.py`)

- Population: `turn_marks` rows with a `clip_path` since 2026-11-27, 5,726 rows
  (`q3.py`). Each row was matched to its turn (voice or overheard) within 2 s, which
  matched 5,521. The clip ring holds 988 of them on disk, from 2026-12-02T19:48:56Z
  on (`q4.py` lists `/home/ryan/voice-clips`). Since 11-27, 209 stood texts hold a
  name, but only 48 of those clips survive.
- Names: from `render_known_people` on the live `mind.people` (`q2.py`): ryan,
  someone, Allison, Reachy, Alec, John, DevOps engineer, plus "robot".
- **(a)**: 49 clips, with the 04:47:55Z clip first. That is the 48 whose stood text
  holds robot, ryan, allison, john, alec or reachy, plus "Alison" (07:20:40Z, spelled
  as the stood text has it). Expected name tokens come from the stood text: 51,
  30 of them "robot".
- **(b)**: 49 clips holding no name. 25 are near-homophones or the coordinator's
  two clips (Robert x5, Alex, Brian, rain/raining x4, done x5, shame, gone, alley,
  "Sleepy" at 04:49:06Z, "You need a nap" at 04:49:36Z). 24 are random other clips
  (`random.Random(777)`). The store held no "who's on" in that window.
- All 163 rows (a, b, trim) are listed in `bench/777/clip_list.tsv`. The three
  clips flagged for the look-ahead and f16 trials are 04:47:55Z, 04:49:06Z and
  04:49:36Z.
- Phrases sent (the step-1 list): `Robot, Hey Robot, Hi Robot, Okay Robot, ryan,
  someone, Allison, Reachy, Alec, John, DevOps engineer`.

## 3. The arms

Command: `python -I bench777.py <scratch> http 18877 ...` and `... ws 18878 ...`, then
`python3 -I analyse.py <rows>.jsonl` (`bench/777/analysis_*.txt`). "Names right" counts
expected name tokens the hypothesis holds. "Invented" counts (b) clips whose text holds
a name the stood text lacks. "Changed" counts (b) texts that differ from boost 0.

Second listen (Parakeet TDT v2, HTTP multipart `speech_contexts`):

| boost | (a) names right | (a) "robot" right | (b) names invented | (b) changed vs 0 |
|---|---|---|---|---|
| 0  | 38/51 | 29/30 | 1 | - |
| 5  | 38/51 | 29/30 | 1 | 0 |
| 10 | 38/51 | 29/30 | 1 | 0 |
| 20 | 38/51 | 29/30 | 1 | 0 |

The single (b) "invention" also shows at boost 0, so no boost causes it: at
2026-12-03T22:16:02Z the stood text was "Alex, we think you did really. Well", and
the stand-in hears "Alec looked like he did really well." unboosted.
04:47:55Z returned "A robot?" at every arm.

Streaming (nemotron-speech-streaming, WebSocket `/v1/realtime`, `speech_contexts` in `session.update`):

| boost | (a) names right | (a) "robot" right | (b) names invented | (b) changed vs 0 |
|---|---|---|---|---|
| 0  | 26/51 | 19/30 | 0 | - |
| 5  | 26/51 | 19/30 | 0 | 0 |
| 10 | 26/51 | 19/30 | 0 | 0 |
| 20 | 26/51 | 19/30 | 0 | 0 |

04:47:55Z returned "A rob" at every arm.

**Does the streaming WebSocket take a context?** Yes. `session.updated` echoes
`speech_contexts` back with its boost (`bench/777/streaming_http_probe.jsonl`, the
`ws_ack` row). The HTTP route on the same model is just as inert: 9 (a) clips at 0,
5 and 20 gave identical text, with "Richie" kept over "Reachy" and "Alison" over
"Allison" (`python -I probe.py <scratch> 18878 ...`).

**Why** (the stand-in's own log, `journalctl --user -u stt777-standin`, `bench/777/standin_server_log.txt`):

    [asr] speech_contexts (word boosting) ignored: this head has no LM; boosting requires the Flashlight decoder (--lm-path/--lexicon).
    [asr] RNNT word boosting requested but no phrases could be tokenized (no embedded SentencePiece tokenizer in the GGUF?); boosting disabled.

This agrees with the server docs (`docs/asr/configuration.md#word-boosting`: "Parakeet
TDT ignore it"; RNNT boosting "requires the SentencePiece tokenizer embedded in current
GGUFs. Reconvert older GGUFs with `convert_model.py`") and with results 103 Part B
("inert at every boost on every route").

**The pick.** No arm invents a name and none changes a word, so this bench cannot
tell the arms apart. The default is 5. That is the highest boost that is distinct on
this server: RNNT requests are clamped at `asr.decoder.boosting_max_boost` 5.0, and
TDT ignores the field. 10 and 20 are 5 on the streaming model once it can boost.
Until the streaming GGUF is reconverted with its tokenizer, the setting changes no
transcript. After that, this bench must be rerun before the boost can be called
safe, because its "invents none" was measured on an inert model.

## 4. The pre-roll arm (planning; decision 346)

The clips: kept clips since 2026-12-03T18:55:07Z with `texts_differ` true and under
1.2 s voiced. Voiced comes from the brain.log `VAD speech_end ... (N s voiced)` line
nearest the row (6 s before to 1 s after), not from `talk_s`. Rows before 04:43:55Z
take the first listen's text from the brain.log `voice: turn ended (...)` line. There
are 65 such clips, 64 counted. The talk-over-playback clip at 04:49:36Z is listed but
not counted, as an echo case. Each clip was re-read by the second listen's model at
boost 0 three ways: as kept (pre-roll 1.0 s as the rows were cut), with the first
0.35 s cut (0.65 s left), and with the first 0.5 s cut (0.5 s, 746's old value).
Command: `python -I bench777.py <scratch> trim 18877 ...`, raw `bench/777/preroll_trim.jsonl`.

| clip | voiced | first listen | second, kept (1.0) | second, 0.65 | second, 0.5 |
|---|---|---|---|---|---|
| 04:47:55.387Z | 0.80 | Hey Robot. | A robot? | A robot? | A robot? |
| 04:49:06.957Z | 0.83 | Sleepy | Slippy. | Slippy. | Slippy. |
| 04:44:20.448Z | 0.90 | I don't really wan | But I'll leave a water. | But I'll leave a lot out. | But I'll leave a one out. |
| 01:08:20.195Z | 0.93 | Hey robot | Hey robot. | Her robot. | Hey Robot. |
| 03:09:57.379Z | 0.51 | Hi Robot | Hirobot | Hirobot. | Hirobot. |
| 12-03 22:54:10.014Z | 0.86 | Hey robot | A robot. | A robot. | A robot. |
| 12-03 23:17:18.684Z | 0.61 | Robot. | Romato. | Robot. | Robot. |
| 01:22:41.659Z | 0.80 | Robot | Robot. | Yeah. | Mm-hmm. |
| 12-03 22:12:43.153Z | 0.54 | Brian, are you still tinkering with Rich? | Ryan, are you still tinkering with Richie? | still tickering with Richie? | still tickering with Richie? |
| 04:49:36.723Z (echo, not counted) | 1.09 | You need enough | You need enough. | need enough. | enough. |

All 65 rows are in the raw file. Counted over 64, with words compared after
lowercasing and dropping punctuation: 0.65 equals kept on 24, and 0.5 equals kept on
24. The second listen agrees with the first listen on 11 as kept, 9 at 0.65 and 12
at 0.5 (`python3 -I bench/777/trim_counts.py bench/777/preroll_trim.jsonl`).

**Does trimming give "Hey Robot" and "Sleepy"?** No. At 1.0 s, 0.65 s and 0.5 s the
second listen hears 04:47:55Z as "A robot?" and 04:49:06Z as "Slippy." The pre-roll
does not cause either error. Shorter pre-roll costs words elsewhere: "Ryan, are
you..." loses its first two words at both cuts, and 01:22:41Z "Robot" becomes
"Yeah." The one clip a cut fixes is 23:17:18Z, "Romato." to "Robot.". A caveat on
voiced: the nearest log line is sometimes a neighbour's segment (five rows read 0.0 s
on long utterances), so the set carries some clips over 1.2 s.

## 5. What would change a name

1. Reconvert the streaming GGUF with its embedded tokenizer (`convert_model.py`). The
   server says that is all RNNT boosting needs, and step 1's phrases then take effect
   on the first listen at the next socket open. Rerun this bench first, because the
   (b) set is the guard against invented names.
2. The second listen cannot boost on any setting. A name fix there is a model or
   decoder choice: CTC with the Flashlight LM and a lexicon, or Nemotron 3.5 RNNT,
   which the docs list with boosting.
