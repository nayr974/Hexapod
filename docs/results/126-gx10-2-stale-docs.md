# Task 126: gx10-2's stale docs, corrected beside what they said

Ryan, 2026-09-30, in the cloud session ("all, in order"), item 6: fix the stale
docs found along the way in `deploy/gx10-2/`.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `0c5b6f7`.
- **Comments and prose only.** `git diff` of `deploy/gx10-2/tts-qwen3-vc.service`
  shows **0 non-comment lines changed**, counted in the same call as the
  patch.
- **Dated corrections are ADDED beside the stale text,** never written over
  it, so the record keeps what was believed and when.

## 1. What was stale, and the evidence

| file | said | is | evidence |
|---|---|---|---|
| `deploy/gx10-2/README.md`, the address table | the bind address is `10.0.0.46`, the Wi-Fi | `192.168.200.2`, the ConnectX-7 address on the /30 to gx10-1, since 2026-09-08 | `box.env:22` `HEXAPOD_BIND_ADDR=192.168.200.2`, and its own comment, lines 15-21 |
| the same README, "Network exposure" | "Bound on `10.0.0.46`" | `192.168.200.2`, and TTS also on `127.0.0.1:8013` | `box.env`; the unit's two `-p` lines |
| the same README, the per-unit notes | TTS keeps `Requires=tier-b-vllm.service` | `Requires=tier-b-qwen36-a3b.service` since task 102 (2026-09-25) | the TTS unit's own `After=` and `Requires=`; `tier-b-qwen36-a3b.service`'s header is the way back |
| `deploy/gx10-2/tts-qwen3-vc.service`, line 1 | "on gx10-1" | gx10-2's overlay, running on gx10-2 | the README |
| the same unit, the sampling notes | `chunk_size: 4` | `voices.json` reads `chunk_size: 8` | `deploy/tts-qwen3-vc/voices.json:6` |
| the same unit, "the voice and the seed" | `run_server.py` is the packaging repo's file, verbatim, at a given sha | ours since tasks 22, 72 and 121; the sha no longer matches | `git log` of the file; it now imports `voice_store.py` beside it |
| the same unit, the same block | "the server hot-reloads [voices.json] on mtime" | **unverified**: no such code is in `run_server.py` | marked UNVERIFIED and pointed at brief 119 Part A, which reads upstream from the image |

**One more stale line, left as it is:** `stt-nemo-speech.service:286` still
has `After=... tier-b-vllm.service`. Ordering against a unit that is not
loaded is a no-op, so it is harmless. It is a DIRECTIVE, and changing it needs
a reload on gx10-2. So it is recorded in the README for gx10-2 to tidy at its
next edit of that unit, rather than changed from here.

**Cited by name, not by line.** The TTS unit gained comment lines near its top,
which shifts every line number below them. The README's new note therefore
cites the unit's `After=` and `Requires=` by name. (Older citations of that
unit by line number, in other results, now point a few lines early; they are
dated records and are left alone.)

## 2. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 492 files.
- **`make test`** on the final tree, 2026-09-30 06:19:15Z to 06:27:27Z:
  - **6,903 passed, 30 skipped, 1 xfailed, exit 0**, with zero test-verdict
    lines;
  - no file was written during the run;
  - the unit-file tests in `tests/deploy/` read the edited unit and passed.

## 3. For gx10-2

When gx10-2 pulls this, systemd's "unit file changed on disk" warning will
fire for `tts-qwen3-vc.service`, because the installed unit is a symlink into
the checkout and its content changed. The change is comments only. By
CLAUDE.md, a `daemon-reload` happens because content changed, so one may be
taken, and it changes no directive. **No restart is needed.**
