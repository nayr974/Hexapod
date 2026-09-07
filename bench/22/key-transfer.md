# Task 22 Part C.3: how the keys reach gx10-1

> ## STEP 0, AND IT IS FIRST: RE-ARM THE KEYS
>
> **2026-09-07: the keys are held back and every engine on this box starts
> KEYLESS.** They were disarmed deliberately before the session ended.
>
> **Why.** The overlays read `~/.config/hexapod/speech-box.env`, and the three
> units are enabled under linger. A reboot would therefore `daemon-reload`, pick
> up the new `ExecStart` lines, and start all three engines **keyed** while
> `gx10-1`'s brain still has none — the robot would lose speech with nobody at a
> keyboard to notice. Holding the values back makes a reboot harmless: it brings
> the engines back exactly as they are today.
>
> **Where they are.** The live values are in
> `~/.config/hexapod/speech-box.env.pending`, mode 600. The file the units read
> keeps its shape with every value commented out. Both are gitignored by the
> `speech-box.env*` pattern.
>
> **Verified, not assumed.** With the live file loaded, `printenv` under
> `systemd-run` shows **zero** of the four key names set, and the STT flag
> variable yields `argc=0` — no dangling `--api-key`. Each engine's own
> behaviour on an absent key: vLLM filters an empty one
> (`api_server.py:285`), the TTS wrapper's `if not _API_KEY` skips the check,
> and STT gets no flag at all.
>
> **To re-arm, as the window's first step:**
>
> ```
> # 1. put the values back in the file the units read
> cp ~/.config/hexapod/speech-box.env.pending ~/.config/hexapod/speech-box.env
> chmod 600 ~/.config/hexapod/speech-box.env
>
> # 2. only now does the new ExecStart become real
> systemctl --user daemon-reload
>
> # 3. then the engines, in order, each verified before the next
> #    (the brain on gx10-1 restarts BEFORE any of these -- see the order below)
> systemctl --user restart tier-b-vllm.service
> systemctl --user restart tts-qwen3-vc.service
> systemctl --user restart stt-nemo-speech.service
> ```
>
> `daemon-reload` must come **before the first engine restart**, not between
> engines: until it runs, the linked overlays still present their old
> `ExecStart` and Tier B would come back on the old command line with no key.
>
> **The order, as the planning session revised it.** Because every engine
> ignores a key until it is configured to check one, `gx10-1`'s brain restarts
> **first** with all three keys in its `brain.env` — harmless against engines
> that are still keyless — and only then does each engine restart with its own.
> The brief's original order would have spent a fail-closed minute per engine.
>
> Each STT restart costs the robot ten seconds of no ear, and always will on
> this box: see the upstream defect in `deploy/gx10-2/README.md`.

**This box does not push secrets through the planning session**, and it cannot
push them to `gx10-1` either. Both directions were checked:

- `gx10-2 -> gx10-1`: refused. `ssh ryan@10.0.0.44` gives
  `Permission denied (publickey,password)`. This box holds one private key,
  `~/.ssh/id_ed25519`, and it is the repository deploy key task 17 generated —
  GitHub only.
- `gx10-1 -> gx10-2`: this box's `~/.ssh/authorized_keys` holds exactly **one**
  key, and it is not gx10-1's:
  `SHA256:4vUGXF3UwF63+w3mNOrZyg5ddjJeu/izmToA6TV4I0M RYAN-LAPTOP\Ryan@RYAN-LAPTOP (NVIDIA Sync)`.
  Unless `gx10-1` holds that same private key — it belongs to Ryan's laptop —
  it cannot log in here.

So the brief's fallback is the live path: **Ryan carries it**, from the machine
whose key both boxes already trust.

## The one command, run on Ryan's laptop

```
scp -3 ryan@10.0.0.46:~/.config/hexapod/speech-box.env \
       ryan@10.0.0.44:~/.config/hexapod/speech-box.env
```

`-3` routes the bytes through the laptop rather than asking one box to open a
session to the other, which is exactly the connection that does not exist. If
the laptop cannot reach `gx10-1` either, it is two commands with a local file in
between, and that file should be deleted afterwards.

## What gx10-1 does with it

The file is not `brain.env`. Its last three lines are the ones the brain reads,
and they go into `~/.config/hexapod/brain.env` there:

```
BRAIN_TIER_B_KEY=...
BRAIN_VOICE_TTS_KEY=...
BRAIN_VOICE_STT_KEY=...
```

`BRAIN_VOICE_STT_KEY` and `BRAIN_VOICE_TTS_KEY` are read by
`gateway_voice/config.py` and reach the two clients (task 22 Part B).

**`BRAIN_TIER_B_KEY` has nowhere to go yet, and that blocks Part D step 1.** See
the results file: `brain/app.py` builds `TierConfig` with no `api_key`, and
nothing in the brain reads an environment variable for it. The name above is
what this task recommends; adding it is one line in `app.py` and is not in this
task's file list.

## Permissions

Mode 600 on both boxes. `scp` preserves neither mode nor ownership by default,
so on `gx10-1`:

```
chmod 600 ~/.config/hexapod/speech-box.env
```
