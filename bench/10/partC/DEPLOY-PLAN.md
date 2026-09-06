# Deploy plan: the play-only Pi patch (task 10 Part C.2)

Written 2026-09-06 with the patch built, committed and statically checked but
**not deployed**. Part B phase 2 (the brain restart for the token) has to land
first; another agent owns that. Nothing in this plan has been run.

The branch: `hexapod/tts-driven` in `~/Repos/RRRobot`, commit `487a4db`, base
`main` @ `eeebaf7`. See `pi-patch.txt` and `pi-patch.diff` beside this file.

---

## 0. Preconditions

| | check | why |
|---|---|---|
| 1 | Part B phase 2 done: the brain is restarted and the robot's two sockets are back | the deploy restarts the app; doing it mid-token-rotation confuses which change broke what |
| 2 | the gateway serves driven speech | `BRAIN_VOICE_DRIVEN_SPEECH` defaults **true** (`brain/gateway_voice/config.py:114`) and is not set in `~/.config/hexapod/brain.env`, so it is on. If it were off the Pi gets `{"error":"tts_unavailable"}` and the reply is silent |
| 3 | `curl -s localhost:18792/health` reports the voice block, port 18800 | the socket the driven request rides |
| 4 | `export PATH=$HOME/.local/bin:$PATH` | `uv`, for the wheel build |

## 1. Check the branch out — the tool builds from the working tree

`robot_deploy.py` runs RRRobot's own `deploy_to_robot_mac.sh` against
`$RRROBOT_ROOT` (default `~/Repos/RRRobot/robot`) **at the current checkout**,
and records the commit in its preflight (`robot_deploy.py:272-276`). There is
no branch or ref argument: whatever is checked out is what ships.

```bash
cd ~/Repos/RRRobot
git checkout hexapod/tts-driven
git log --oneline -1            # expect 487a4db  voice: play-only TTS ...
git status --short              # expect ONLY: M robot/pyproject.toml
```

`robot/pyproject.toml` is dirty before the deploy (version `0.2.561`, left by
the task 09/10 deploys) and the script bumps it again, so the preflight will
print `commit 487a4db  (DIRTY WORKING TREE)`. That is expected here and is not
a reason to stop. The wheel it builds will be **`rrrobot-0.2.562`**.

## 2. Add the flag to the overrides — NOT DONE YET

One line to append to `body/env/overrides.env`, with the comment block the
file's style asks for. **It is deliberately not in the file today**, so that a
deploy run before this point cannot turn the mode on by accident:

```
# Play-only TTS: the gateway cuts, synthesises and streams the whole reply and
# the robot only plays it (docs/contracts/voice-protocol-v1.md section 10,
# v1.1; RRRobot branch hexapod/tts-driven). false — or the key absent — is v1
# byte for byte, which is what makes the rollback a flag flip.
TTS_DRIVEN_BY_GATEWAY=true
```

It is a flag, not a secret: it goes in the tracked file as a literal, like
`AMBIENT_AUDIO_ENABLED`. The merge adds it as a **new key** (the robot's live
`.env` has 39 keys and this is not one of them), so watch for it as an
addition in the masked diff rather than a change.

## 3. Deploy

```bash
cd ~/Repos/Hexapod
export PATH=$HOME/.local/bin:$PATH

make robot-pull-env                 # ALWAYS first: never deploy from a stale pull
make robot-deploy DRY=1             # prints every command, runs none; read the masked diff
make robot-deploy YES=1             # the real one
```

`make robot-deploy YES=1` is the exact invocation. It expands to
`python3 body/deploy/robot_deploy.py --yes` and does, in order: refuse without
a pull → record the RRRobot commit → run `deploy_to_robot_mac.sh` (build,
upload, install, EOU/PID/cap/camera/coral side effects, `-SkipEnv`,
`-SkipDaemonRestart`) → stock the rollback wheel → merge `overrides.env` over
the pulled `.env` → masked diff → scp + `chmod 600` → restart the daemon →
wait for the daemon → `POST /api/apps/start-app/rrrobot` → wait for `running`.

Expect ~13 s of daemon wait, then the body socket back ~35-45 s in and the
voice socket ~56-66 s in (`body/deploy/README.md`, "Restarts").

In the dry run's masked diff, exactly one line should be new:
`+TTS_DRIVEN_BY_GATEWAY=true`. If anything else moved, stop — the pull is
stale or the overrides file was edited beyond this plan.

## 4. What to verify

### 4a. The brain, that the socket attached as driven

```bash
tail -f ~/.local/state/hexapod/log/brain.log | grep -E "attached as driven|tts_unavailable|no run watcher"
```

* **want**: `voice: socket <id> attached as driven speech`
  (`gateway_voice/session.py:504`), **once per reply** — the Pi opens a fresh
  per-reply socket, so one attach per utterance, not one per turn-and-a-half.
* **failure**: `voice: a driven 'tts' arrived but this brain has no run
  watcher` (`session.py:484`) followed by `tts_unavailable`. That is the
  gateway's half being off, not the patch; fix the brain or flip the flag back.

Also confirm the per-turn ledger rows land (Part A.2) and that the run's
`marks` show one TTS request instead of several.

### 4b. The Pi journal, that it is one request and one audio pair

```bash
ssh pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso \
    --since '-5 min' --no-pager" | grep -E "cortex tts|ws-speak summary|forcing end"
```

Per utterance, want:

| line | expected under the flag |
|---|---|
| `cortex tts: driven request (gateway drives the whole reply)` | **exactly one** per reply |
| `cortex tts send_text frame (N chars)` | **none at all** — a single one means the flag did not reach the process |
| `ws-speak summary seq=... wall=... spoken=N chars underrun_chunks=... ws_arrival[...]` | one per utterance, as today; `spoken` is still the whole reply because the echo gate is fed from the command stream, not the socket |
| `cortex tts: forcing end after %.1fs idle` | **none**. It is the accounting going wrong, and it is the one warning that matters |

And exactly one `audio.start` / one `audio.end` per reply on the wire. The
Pi does not log those individually; the proxy is the summary line's
`ws_arrival[chunks=...]` being one continuous run and the reply being spoken
**whole**. **The failure mode to watch for is a reply truncated after its
opening phrase** — that is a pair count of more than one per request.

### 4c. The three behaviours that must not have moved

* a slow reply still chirps and still runs the thinking loop, and both still
  stop at the first delta;
* a mid-reply barge-in still cuts the speaker and plays the clobber beep, and
  the next turn is accepted;
* partials of the robot's own speech still do not barge in — but see the
  known risk on long replies in the results file (`ECHO_FRESHNESS_S` is
  measured from the last text delta, not from playback).

## 5. Rollback

Two independent halves, and the flag is the cheap one.

**Flag only (no redeploy, ~1 turn of downtime).** The flag lives in the
robot's `.env`, read at process start, so:

```bash
# on the Pi's .env, the merged file the deploy wrote:
ssh pollen@10.0.0.43 "sed -i 's/^TTS_DRIVEN_BY_GATEWAY=true/TTS_DRIVEN_BY_GATEWAY=false/' \
    <apps_venv>/lib/python3.x/.env"
# then restart the app: POST /api/apps/start-app/rrrobot (the daemon API), or
# the Reachy Mini Control app's launch button
```

`false` is v1 byte for byte: `send_text` and `flush_sentence` stop returning
early, the Pi chunks and sends per-clause `tts` frames again, and the gateway
answers per clause as it always did. **No redeploy, and the 0.2.562 wheel can
stay on the robot** — this is the whole point of the flag. Do the same edit in
`body/env/overrides.env` before the next deploy, or the next merge puts `true`
straight back.

**Full rollback (the wheel too).**

```bash
cd ~/Repos/Hexapod
make robot-rollback DRY=1
make robot-rollback YES=1
```

`body/env/wheels/` keeps the last two deployed wheels and the tool takes the
**second newest**, which after this deploy is **`rrrobot-0.2.561`** — the
current `main` build, the one on the robot today. It also restores the second
newest `body/env/history/*-deploy.env`, which is the merged file **without**
`TTS_DRIVEN_BY_GATEWAY`, so the wheel and the flag go back together in one
command. `--wheel-only` / `--env-only` split them if only one half is wrong.

Not rolled back, and not needing it: the motor PID patch, the `CAP_SYS_NICE`
grant, the camera override, the Coral runtime.

Afterwards, `git checkout main` in `~/Repos/RRRobot` so the next deploy from
that tree is a `main` build again. The branch stays in the clone either way —
it is Ryan's repository and it is **never pushed**.

## 6. If it misbehaves, in order

1. **Reply truncated after its first phrase** → the pair count is wrong (more
   than one `audio.start`/`audio.end` per request). Flag off, keep the wheel,
   and the gateway's `_begin_audio` is where to look, not the Pi's counting.
2. **Silence and `tts_unavailable`** → the gateway's driven speech is off.
   Flag off; no Pi change is implicated.
3. **`forcing end after %.1fs idle` on long replies** → the backstop after
   `send_end()`. It is already 10 s when driven (3 s in v1); raise
   `_END_IDLE_GRACE_DRIVEN_S` in `cortex_client.py`, do not touch the counting.
4. **Self-barge-in at the tail of a long reply** → the `ECHO_FRESHNESS_S`
   risk. Flag off is the immediate answer; the real fix stamps
   `_current_tts_text_last_add_t` from playback and is a separate change.
5. Anything else, or two of these at once → full rollback (section 5) and
   record it. The flag flip costs one app restart; there is no reason to
   debug in front of the robot.
