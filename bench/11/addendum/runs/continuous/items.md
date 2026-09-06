# addendum arm 1: continuous: items 2 and 3 on the robot

## Every turn: state, the user text, the reply, `runs.gate`

| # | run | state | user text | assistant text | assistant chars | runs.gate |
|---|---|---|---|---|---|---|
| 1 | `r4799a297c584` | FINAL | 'Mother dear father, do you hear me?' | "Ryan's right there, 1.4 m ahead. Answering.\n\n[EMOTION:surprised] Do I?" | 137 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 2 | `ra203b7bf050a` | FINAL | 'Sit in an action because I am a girl.' | "[EMOTION:confused] Wait, what?\n\n[LOOK:ryan] That sentence doesn't mean" | 235 | `presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued` |
| 3 | `r17bc583aa37c` | FINAL | 'He is supposed to sign all the cheques of the concern.' | 'Hm — that line keeps landing in my recall like a stuck needle, repeate' | 375 | `presence:daemon-stale rest:awake floor:solo` |
| 4 | `r3970e3a1d2e1` | FINAL | 'Thinking of all this, I went to sleep.' | 'Thinking of all this, I went to sleep.' | 38 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 5 | `ra5fe1850c3a6` | FINAL | 'The proof was in three long slips. I had left them all toget' | "Three long slips, all left together — that's the kind of thing that's " | 221 | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` |
| 6 | `rbb841a4fc8f2` | FINAL | "Yes, but that's just the beauty of her passion." | "[EMOTION:affectionate] It is, isn't it? There's something about someon" | 290 | `presence:daemon-stale rest:awake floor:solo` |
| 7 | `rff8c519e6f17` | FINAL | 'The letter ran as follows.' | "I'll start by checking the current state of the workspace and understa" | 106 | `presence:daemon-stale rest:awake floor:solo` |
| 8 | `rcca5cd07f342` | FINAL | 'Seeing that I am so fine.' | '[EMOTION:happy] Glad to hear it.' | 32 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 9 | `r0b2e108342aa` | FINAL | 'They asked him to come to see them in Chelsea and they spoke' | 'I\'m not sure who "they" is here, or what story this line belongs to — ' | 162 | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 10 | `r74c91b1bef3f` | FINAL | 'In the silence, their dark fire kindled the dusk into a tawn' | "That line's been echoing a few times today — is it yours, or something" | 104 | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` |

## Item 2: the structural-silence turn

- run `r3970e3a1d2e1`: state **FINAL**, reason '', assistant text 'Thinking of all this, I went to sleep.' (38 chars), `runs.completion_tokens` 11
- the Pi's journal lines mentioning `r3970e3a1d2e1`: 25
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.656 [INFO] rrrobot.run_tracker: chat event: state=delta runId=r3970e3a1d2e1 text='Thinking'
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.656 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 8 chars): Thinking
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.656 [INFO] rrrobot.audio_coordinator: dispatch: stream begin (seq=r3970e3a1d2e1-stream, runId=r3970e3a1d2e1)
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.657 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.748 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 3 chars):  of
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.749 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.850 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 4 chars):  all
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.850 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.958 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 5 chars):  this
      2026-09-06T15:18:03+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:03.959 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.049 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 1 chars): ,
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.051 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.154 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 2 chars):  I
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.155 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.260 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 5 chars):  went
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.261 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.350 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 3 chars):  to
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.351 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.457 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 6 chars):  sleep
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.458 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.539 [INFO] rrrobot.audio_coordinator: Proactive message received (runId=r3970e3a1d2e1, 1 chars): .
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.539 [INFO] rrrobot.audio_coordinator: dispatch: stream extend (seq=r3970e3a1d2e1-stream, 1 new segments)
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.668 [INFO] rrrobot.run_tracker: chat event: state=final runId=r3970e3a1d2e1 text='Thinking of all this, I went to sleep.'
      2026-09-06T15:18:04+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:04.673 [INFO] rrrobot.audio_coordinator: dispatch: stream end (seq=r3970e3a1d2e1-stream, runId=r3970e3a1d2e1)
      2026-09-06T15:18:08+01:00 reachy-mini daemon_launcher.sh[62380]: reachy_mini.apps.manager.runner - WARNING - 15:18:08.333 [INFO] rrrobot.audio_subprocess [audio]: ws-speak summary seq=r3970e3a1d2e1-stream: wall=4.67s first_text_at=18ms spoken=47 chars underrun_chunks=1 buffered_at_end=0 ws_arrival[chunks=150 slow=4 max_gap=526ms behind=1669ms]

## Item 3: queued turns

- `ra203b7bf050a`: `presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued` -- **full trace + admission:queued**

Every `runs.gate` in this arm's snapshot that mentions `queued`, ten or not:
  r0656c5487ee3: 'queued'
  r1500bec76172: 'queued'
  r1a3d65c9ecaf: 'queued'
  r2363242760a6: 'queued'
  r402e42d5064e: 'queued'
  r4f5cf208b192: 'queued'
  r5966ac4e3775: 'queued'
  r6e7fe784f159: 'queued'
  r7f5994dd4183: 'queued'
  ra203b7bf050a: 'presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued'
  rceff30c619d5: 'queued'
  re94a637bd4ae: 'queued'
  rf2e619b52316: 'queued'

- rows whose `gate` is the bare string `queued` (Part F's defect): **36**
