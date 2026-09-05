# Reference voice for task 05

`voice.wav` and `voice.txt` are the cloned-voice reference the RRRobot
stack uploads to Fish s2-pro as the "sohee" speaker. Copied unchanged on
2026-09-05 from the RRRobot repository, `cortex/engines/fish-s2/ref/`,
last changed there in commit 60f97ac (2026-07-06, "Migrate TTS from
Qwen3-TTS to Fish Audio s2-pro").

| file | format | sha256 |
|---|---|---|
| `voice.wav` | 24 kHz, mono, 16-bit PCM, 9.68 s, 464,684 bytes | `3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab` |
| `voice.txt` | the reference transcript Fish takes as `ref_text`, 142 bytes | see `git log -p` |

Owner-provided reference for local TTS, the consent string RRRobot's
`run-fish-s2.sh` sends with it. Use it as the cloning reference for every
engine in task 05 Part A, and keep the LibriSpeech stand-in column only if
it was already measured before this file arrived.
