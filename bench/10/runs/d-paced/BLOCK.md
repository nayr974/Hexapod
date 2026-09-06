# Part D arm 2 (paced): THE BLOCK, recorded verbatim at the moment it was found

$ date -u -> 2026-09-06T10:15:43Z

## The harness output, whole
```
store: /home/ryan/.local/share/hexapod/hexapod.db (ledger max id 84)
connect: ws://127.0.0.1:18800/v1/realtime?session=reachy&drive=1&speak=0  auth: Bearer header
[1/10] 5639-40744-0009  2.38s  ...
    final='Mother dear father, do you hear me?' run=r53ddf690b874 drive_row=y driven_row=y
[2/10] 4970-29095-0034  5.81s  ...
    final='Sit in an action because I am a girl.' run=r6e7fe784f159 drive_row=y driven_row=y
[3/10] 6829-68769-0028  3.29s  ...
    final='He is supposed to sign all the cheques of the concern.' run=- drive_row=n driven_row=n
[4/10] 8455-210777-0029  3.08s  ...
Traceback (most recent call last):
  File "/home/ryan/.local/share/uv/python/cpython-3.12.14-linux-aarch64-gnu/lib/python3.12/asyncio/runners.py", line 118, in run
    return self._loop.run_until_complete(task)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/ryan/.local/share/uv/python/cpython-3.12.14-linux-aarch64-gnu/lib/python3.12/asyncio/base_events.py", line 691, in run_until_complete
    return future.result()
           ^^^^^^^^^^^^^^^
  File "/home/ryan/Repos/Hexapod/bench/10/mic_feed.py", line 757, in feed_all
    record = await feed_one(
             ^^^^^^^^^^^^^^^
  File "/home/ryan/Repos/Hexapod/bench/10/mic_feed.py", line 843, in feed_one
    drive_row, driven_row, last_id, seen = await wait_for_turn(
                                           ^^^^^^^^^^^^^^^^^^^^
  File "/home/ryan/Repos/Hexapod/bench/10/mic_feed.py", line 666, in wait_for_turn
    await asyncio.sleep(args.poll_s)
  File "/home/ryan/.local/share/uv/python/cpython-3.12.14-linux-aarch64-gnu/lib/python3.12/asyncio/tasks.py", line 665, in sleep
    return await future
           ^^^^^^^^^^^^
asyncio.exceptions.CancelledError

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "/home/ryan/Repos/Hexapod/bench/10/mic_feed.py", line 1177, in <module>
    raise SystemExit(main())
                     ^^^^^^
  File "/home/ryan/Repos/Hexapod/bench/10/mic_feed.py", line 1168, in main
    result = asyncio.run(feed_all(args, inputs, out))
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/ryan/.local/share/uv/python/cpython-3.12.14-linux-aarch64-gnu/lib/python3.12/asyncio/runners.py", line 195, in run
    return runner.run(main)
           ^^^^^^^^^^^^^^^^
  File "/home/ryan/.local/share/uv/python/cpython-3.12.14-linux-aarch64-gnu/lib/python3.12/asyncio/runners.py", line 123, in run
    raise KeyboardInterrupt()
KeyboardInterrupt
```

## The runs table from 10:01Z (read-only, the live store)
```
$ select id, ts, run_id, state, ttft_ms, total_ms, completion_tokens, error from runs where ts >= '2026-09-06T10:01' order by id;
   (110, '2026-09-06T10:02:07.262Z', 'r53ddf690b874', 'PENDING', None, None, None, None)
   (111, '2026-09-06T10:02:07.524Z', 'r53ddf690b874', 'STREAMING', 262, None, None, None)
   (112, '2026-09-06T10:02:11.121Z', 'r53ddf690b874', 'FINAL', 262, 3858, 30, None)
   (113, '2026-09-06T10:02:28.555Z', 'r7494ed22b522', 'PENDING', None, None, None, None)
   (114, '2026-09-06T10:02:28.810Z', 'r7494ed22b522', 'STREAMING', 255, None, None, None)
   (115, '2026-09-06T10:02:41.513Z', 'r7494ed22b522', 'FINAL', 255, 12957, 46, None)
   (116, '2026-09-06T10:02:41.514Z', 'r6e7fe784f159', 'PENDING', None, None, None, None)
   (117, '2026-09-06T10:02:41.876Z', 'r6e7fe784f159', 'STREAMING', 363, None, None, None)
   (118, '2026-09-06T10:03:51.569Z', 'r6e7fe784f159', 'FINAL', 363, 70054, 132, None)
   (119, '2026-09-06T10:04:12.122Z', 'rdd727ec05094', 'PENDING', None, None, None, None)
   (120, '2026-09-06T10:04:12.381Z', 'rdd727ec05094', 'STREAMING', 259, None, None, None)
```

## The decode_pacing ledger rows (the paced-engagement check)
```
$ select json_extract(json,'$.run_id'), json_extract(json,'$.mode'), json_extract(json,'$.bursts')
    from ledger where source='gateway' and json_extract(json,'$.event')='decode_pacing' order by id desc limit 10;
   2026-09-06T10:02:11.121Z {'run_id': 'r53ddf690b874', 'mode': 'paced', 'bursts': 1, 'wait_s': 0.0, 'burst_tokens': 40, 'buffer_s': 6.0, 'chars_per_s': 15.0, 'prompt_tokens': 14444, 'cached_tokens': 14112, 'completion_tokens': 30}
   2026-09-06T10:02:41.513Z {'run_id': 'r7494ed22b522', 'mode': 'paced', 'bursts': 2, 'wait_s': 6.731, 'burst_tokens': 40, 'buffer_s': 6.0, 'chars_per_s': 15.0, 'prompt_tokens': 28928, 'cached_tokens': 28224, 'completion_tokens': 46}
   2026-09-06T10:03:51.569Z {'run_id': 'r6e7fe784f159', 'mode': 'paced', 'bursts': 4, 'wait_s': 44.42, 'burst_tokens': 40, 'buffer_s': 6.0, 'chars_per_s': 15.0, 'prompt_tokens': 58020, 'cached_tokens': 56448, 'completion_tokens': 132}
```

## The turns table over the window
```
  2026-09-06T10:02:07.262Z r53ddf690b874 user 'Mother dear father, do you hear me?'
  2026-09-06T10:02:11.121Z r53ddf690b874 assistant "I hear you. [EMOTION:surprised]\n\nBut I don't have a mother or a father. I'm a robot."
  2026-09-06T10:02:28.555Z r7494ed22b522 user 'Why should I rust? And be stupid.'
  2026-09-06T10:02:41.513Z r7494ed22b522 assistant "[EMOTION:confused] Rust… why? And be stupid? That's… a lot to pack into one sentence at 3am. Are you"
  2026-09-06T10:02:41.514Z r6e7fe784f159 user 'Sit in an action because I am a girl.'
  2026-09-06T10:03:51.568Z r6e7fe784f159 assistant 'The user wants me to "sit in an action" and mentions they are a girl. This seems like a roleplay or '
  2026-09-06T10:04:12.122Z rdd727ec05094 user 'He is supposed to sign all the cheques of the concern.'
```

## What happened, and where it stopped

`rdd727ec05094` — input 3, `He is supposed to sign all the cheques of the
concern.` — went `PENDING` at 10:04:12.122Z, `STREAMING` at 10:04:12.381Z, and
**never reached a terminal**. It was still `STREAMING` at 10:13:37Z, 9m 25s
later, when the harness was stopped. It is the only run in the window with no
`FINAL` / `ABORTED` / `ERROR` row.

Turn 4's transcript was produced at 10:11:24 (the harness had moved on after its
420 s turn timeout) and **was never submitted** — there is no
`POST /v1/chat/completions` after 10:05:07.572 in the brain log. The hung run
holds the session; every turn behind it is blocked. The arm cannot produce ten.

### The brain log, verbatim, from the last burst to the end

```
2026-09-06 10:04:12,081 INFO    brain.gateway_voice.turn_end: voice: VAD speech_end at audio 128.480 s (end of speech 128.128 s, 3.05 s voiced)
2026-09-06 10:04:12,121 INFO    brain.gateway_voice.session: voice: turn ended (silence:0.35): 'He is supposed to sign all the cheques of the concern.'
2026-09-06 10:04:12,154 INFO    httpx: HTTP Request: POST http://127.0.0.1:8000/v1/chat/completions "HTTP/1.1 200 OK"
2026-09-06 10:04:12,435 INFO    brain.gateway_voice.server: voice: socket open on session reachy (drive=False, speak=True, driven_ok=True, vad=True)
2026-09-06 10:04:12,445 INFO    brain.gateway_voice.session: voice: socket 85431333 attached as driven speech
2026-09-06 10:04:13,692 INFO    httpx: HTTP Request: POST http://127.0.0.1:8013/v1/audio/speech "HTTP/1.1 200 OK"
   ... bursts at 10:04:25,477 / 10:04:41,981 / 10:04:57,175 / 10:05:07,572 (POST /v1/chat/completions),
       clause synthesis at 10:04:20,390 / :27,305 / :36,481 / :43,445 / :51,432 / 10:04:59,755 / 10:05:07,428 ...
2026-09-06 10:05:07,428 INFO    httpx: HTTP Request: POST http://127.0.0.1:8013/v1/audio/speech "HTTP/1.1 200 OK"
2026-09-06 10:05:07,572 INFO    httpx: HTTP Request: POST http://127.0.0.1:8000/v1/chat/completions "HTTP/1.1 200 OK"
2026-09-06 10:11:24,086 INFO    brain.gateway_voice.turn_end: voice: VAD speech_end at audio 560.448 s (end of speech 560.096 s, 2.37 s voiced)
2026-09-06 10:11:24,126 INFO    brain.gateway_voice.session: voice: turn ended (silence:0.35): 'Thinking of all this, I went to sleep.'
```

Nothing between 10:05:07,572 and 10:11:24,086: no burst, no clause, no error, no
`stall-timeout`. The 120 s inactivity watchdog cannot fire, by design —
`engine.py:_await_buffer` re-arms it on every nap ("waiting on the speaker is not
the provider stalling").

### The Pi's side: it drained and then waited

`pi-journal.txt`, local time (+01:00), so subtract an hour. The Pi's speaker
buffer sat pinned at its 3000 ms high-water mark — `write()` blocking on
backpressure — until 11:05:21, then drained to empty in 2.5 s and the log stops:

```
11:05:20.863  speaker-buffer: ~3008 ms queued (48128 samples) | thinking=no streaming=1
11:05:21.364  speaker-buffer: ~2800 ms queued (44800 samples) | thinking=no streaming=1
11:05:21.870  speaker-buffer: ~2288 ms queued (36608 samples) | thinking=no streaming=1
11:05:22.372  speaker-buffer: ~1776 ms queued (28416 samples) | thinking=no streaming=1
11:05:22.873  speaker-buffer: ~1264 ms queued (20224 samples) | thinking=no streaming=1
11:05:23.374  speaker-buffer:  ~752 ms queued (12032 samples) | thinking=no streaming=1
11:05:23.875  speaker-buffer:  ~240 ms queued  (3840 samples) | thinking=no streaming=1
```

There is **no `ws-speak summary` line for `rdd727ec05094`** and no
`cortex tts: forcing end after ... idle` — the Pi's per-reply socket is still
open, still `streaming=1`, waiting for audio that will never come, and the
driven mode's 10 s idle backstop is armed only by `send_end()`, which the
gateway never sent. The robot went silent mid-sentence and stayed that way.

### The mechanism, from the code (read only; nothing under `brain/` was edited)

A circular wait between the paced engine's release threshold and the clause
cutter's forced-cut ceiling.

* `engine.py:_await_buffer` holds the next burst until
  `SpeechProgress.unspoken_seconds()` falls under `BRAIN_PACING_BUFFER_S`. At the
  defaults that is `6.0 s x 15 chars/s` = **90 characters** of
  emitted-minus-spoken.
* `pacing.py:SpeechProgress` counts `note_emitted` on every delta's speech text
  (`session.py:_on_delta`, after `parse_tags`) and `note_spoken` only when a
  **clause's** audio has gone out (`session.py:_speak`). Text sitting inside
  `ClauseCutter` — emitted, not yet a clause — is unspoken by that accounting.
* `gateway_voice/tts.py`: `FIRST_CUT_MAX_CHARS = 70`, **`LATER_CUT_MAX_CHARS = 200`**.
  The cutter releases on a sentence mark or, failing one, at 200 characters.

So whenever a burst ends with the cutter holding **91 to 200 characters** that
carry no sentence mark, the engine sees 6.07–13.3 s unspoken and waits; the
cutter will not release those characters until *more text arrives*; more text
arrives only when the wait ends. Neither side moves. The wait's own escape hatch
— "the wait ends the moment the session's hook stops being the one it started
on" (`_await_buffer`) — does not fire either, because the hook is the
**session's** now and the Pi's microphone socket keeps it alive indefinitely.

The threshold that decides when to decode more (90 chars) is **below** the
ceiling at which text is guaranteed to be handed to the TTS (200 chars). That
inequality is the bug. It is a property of the shipped defaults, not of this
harness: nothing the measurement did could avoid it, and it will reach a person
at the robot the same way.

### Evidence it is not the harness

* Utterances 1 and 2 completed normally through the same socket with the same
  flags, `bursts` 1 and 4, both with `drive_row=y driven_row=y`.
* The hung run's own first four bursts and seven clause syntheses went out
  normally; it stopped between bursts, not at the start.
* The harness only polls the store read-only; it sent nothing to the brain
  after the audio, and its 420 s timeout is a *client* bound that has no effect
  on the run.

## What was done about it

Per the task's rule — record verbatim, stop the arm, do not edit `brain/` — the
harness was stopped with a `SIGINT` to its own pid (`kill -INT 256079`, no
pattern kill) at 10:13:37Z. The hung run was cleared by the arm-restoring brain
restart recorded in `restart-restore.txt`; it is left in the store as a
`STREAMING` row with no terminal, which is the honest record of what happened.
