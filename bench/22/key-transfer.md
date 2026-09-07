# Task 22 Part C.3: how the keys reach gx10-1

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
