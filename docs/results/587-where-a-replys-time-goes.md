# 587: where a reply's time goes
no-row-moved: a read (decision 209); serves `personality.md` 3 and the latency invariants.

## The table: from the end of his words to the first sound (ms)

| # | span (consecutive; they add up) | live stand-in med (p90), n=61 | bench 583, no tool, med (p90) | whose |
|---|---|---|---|---|
| 1 | endpointing: speech_end -> commit | 512 (512) | not in the bench | neither (VAD hold) |
| 2 | STT incl. second pass: commit -> final | 43 (84); second pass 17 (37) | not in the bench | neither (STT) |
| 3 | brain assembly: final -> request 1 sent | 92 (850) | not in the bench | neither (brain) |
| 4 | prefill -> first token (TTFT) | 678 (1503), uncached 561 | **301 (327)**, n=54 | model |
| 5 | first token -> first speakable chunk cut | 653 (867) | 700 (1017), n=52 | model |
| 6 | TTS: chunk in -> engine first byte | 587 (608) | 590 (630), n=52 | TTS |
| 7 | transport + Pi playback start: first byte -> first heard | 84 (107) | not in the bench | neither (link, Pi) |
| | total (row's own `speech_end_to_first_heard_ms`) | 2813 (5183) | 4+5+6: 1646 (1927) | |

**Population 1 is too few: 0 of his turns exist on `reachy` since 583's
restart at 08:07:19Z** (`turns`, role user, source IN voice/web, read
09:51:40Z; his last was 07:39:34Z). The live column is a STAND-IN, labelled:
his voice turns 2026-11-22 00:00 to 08:07:19Z, before 583 (brains 351abd24,
353e738f, 485c6a6f, d2aafb3e, 1616403d). It has 77 turns, of which 61 joined.
Left out: 6 tool turns, 6 not voice/web, 4 with no `first_heard`, and 6 with
no mic row on the key. Spans 1-3 and 5-7 do not depend on the prompt shape.
Span 4 does, and 583 changed it: the bench column has it.

The largest span is **the model's**. Before 583 it was prefill (678 ms). On
583's shape it is generation to the first chunk (700 ms). The two model spans
are 1331 of 2813 ms live. The TTS is a flat ~590 ms. Endpointing is a fixed
512 ms (`BRAIN_VOICE_MIN_SILENCE_S=0.5`, rounded to the VAD window).

## The rest of the reply: model tokens/s against the TTS real-time factor

| quantity | live stand-in | bench 583 (all 61 turns) |
|---|---|---|
| model continuation decode, tok/s | 27.3 (p90 55.2), n=27 | 25.5 (33.8), n=39 |
| model spoken chars/s after chunk 1 | (not stamped) | 54.6 (93.9), n=37 |
| speech: spoken chars per audio second | | 12.5 (15.1) |
| TTS RTF, later clauses (audio s / wall s) | 1.2 (1.3), n=33 | 1.202 (1.30), n=65 |
| TTS idle waiting for text (> 5 ms) | 1 of 33 later clauses | 2 of 65, both after a tool call |
| text ready, waiting on the TTS (backlog) | | 3263 ms (p90 15925) |
| computed playout runs dry | | 2 of 65, both after a tool call |

**After the first chunk the speech waits on the TTS, not the model.** The model
writes about 55 spoken characters a second. The TTS turns out about 15 a
second (1.2 x 12.5), so text piles up in front of it. That backlog has a
median of 3.3 s. The engine was idle for text only after a tool round trip. An
RTF above 1 keeps the speaker fed: the computed playout ran dry only on those
same two tool turns (784 and 531 ms).

## What the first speakable chunk is (from the code)

`ClauseCutter._first_boundary` (`gateway_voice/tts.py:2068`) decides it, for
the engine (`pacing.cut_at_first_clause`) and the driven session alike. The
first match wins:

- a sentence end `.!?…` followed by whitespace, once 21 SPOKEN characters
  are out. Stage tags count zero. The 21 is `BRAIN_FIRST_CLAUSE_MIN_S=1.0`
  through `PacingConfig.first_clause_min_chars`;
- or `, ; :` or a dash after 8 words;
- or a forced cut at 120 characters (`BRAIN_VOICE_TTS_FIRST_CUT_CHARS`);
- or the end of the stream.

Under `first_clause_hold`, request 1 is aborted at that cut.

Live, the first chunk was 17 tokens (p90 23), 30 spoken characters (p90 47)
and 2.6 s of audio. It ended on `boundary` 39 times, `end_of_stream` 20 and
`head_end` 2. Span 5 is about 40 ms per token, the stage tags' tokens
included. The Pi's attach (first delta to the Pi, back to `{tts, driven}`)
comes 288 ms after the first token. It held the cut back on only 1 of 61
turns, so it is hidden inside span 5.

## Unmeasured (nothing stamps these; not estimated)

- **Pi mic capture to the brain**, ahead of span 1. `speech_end` is stamped on
  the brain's clock when the VAD hears the frames. Its stamp would be a
  capture time on each mic frame from `body/shell/audio.py`, set against
  `gateway_voice/ingest.py`'s arrival.
- **Device output after the body's playback stamp**, the tail of span 7:
  `first_heard` is the body's `playback` frame (`heard.source=body_stamp`).
  The ALSA/DAC delay behind it would be stamped from the device's hardware
  play position in the shell's speaker loop.
- **Engine queue vs prefill inside span 4.** `ttft_ms` is the gateway's whole
  wait. The split would be stamped from the engine's per-request scheduled
  time.
- Live `body.speaker.underruns_speech` is 1 on all 61 replies; not explained here.

## Commands

Live (read only, gx10-1, `?mode=ro`, scripts scp'd to /tmp and deleted after):

    ssh ryan@192.168.88.1 'python3 /tmp/p587_spans.py 2026-11-22T08:07:19'
    ssh ryan@192.168.88.1 'python3 /tmp/p587_spans.py 2026-11-22T00:00:00 \
        2026-11-22T08:07:19 --json /tmp/p587_ref.json'

`/tmp/p587_spans.py` is `bench/587/spans_live.py`. Its output and the knobs
(brain environ, one name per read, pid 197983) are in `bench/587/live-ref.txt`,
and the rows are in `live-ref-rows.json`. The joins are by run_id:
`turn_admitted`, the reply's `turn_marks`, the mic row on `speech_end_key`,
`model_gateway` consumer=turn, `tts_trace`, `decode_pacing`, `tool_loop` and
`body.speaker`. Every row's spans summed to its own total within 0.05 ms.

Bench: bce6a06f21, run by the parent on gx10-1, 10.05 min, started
10:16:23Z. Engine `qwen3.8-flash-next` on :18300; TTS
`http://192.168.88.3:8013`; session `bench-587`. It made 124 TTS calls, none
capped or in error, and none overlapped a live TTS clause.

    git -C /home/ryan/build/wt-587 archive bce6a06f21 | ssh ryan@192.168.88.1 \
        'mkdir /tmp/bench587 && tar -x -C /tmp/bench587'
    ssh ryan@192.168.88.1 'systemd-run --user --unit=bench587 --collect \
        -p WorkingDirectory=/tmp/bench587 -E PYTHONPATH=brain/src:mind/src:body/src:perception/src \
        /home/ryan/Repos/Hexapod/.venv/bin/python /tmp/bench587/tools/bench_587.py \
        --engine http://127.0.0.1:18300 --out /tmp/bench587/out --shapes 583 --no-render \
        --block 1600 --first-min-chars 21 --tts-max-calls 250 --max-minutes 25'

The raw output is in `bench/587/run1/`, and the "rest of the reply" column is
its `summary.json` `tts`. The no-tool column comes from
`python3 bench/587/bench_notool.py bench/587/run1/turns.jsonl`. The bench left
out 7 tool turns, and 2 replies were stage tags with no words.
