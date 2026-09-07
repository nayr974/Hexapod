# Task 22 results: keys on the speech box

Brief: `docs/tasks/22-speech-box-keys.md`
Host: **`gx10-2`**. Parts A to C restarted nothing and touched none of the three
units, which served `gx10-1`'s brain throughout — this box has been the robot's
speech path since task 19 ended at 14:14Z. No GPU was used. Part D waits for a
window from the planning session.

Raw: `bench/22/`.

## Part A: what each engine can do on its own

Full record: `bench/22/part-a-mechanisms.md`. Scoped from installed source,
shipped docs and the binary's own strings — nothing was launched.

| Engine | Mechanism | Guarded | Open | Refusal |
|---|---|---|---|---|
| Tier B | `--api-key` **or `VLLM_API_KEY`** | `/v1`, `/v2`, `/inference`, `/cohere` | `/health`, `/metrics`, `OPTIONS` | `401` `{"error": "Unauthorized"}` |
| STT | `--api-key` only, no env var | `/v1/*` incl. `/v1/realtime` | `/health`, readiness, version, playground | `401` `missing or invalid bearer token` |
| TTS | our wrapper's `_require_bearer`, `TTS_API_KEY` | everything else | `/health`, `OPTIONS` | `401` `{"error": "Unauthorized"}` |

**`/health` is open on all three without configuration**, so task 19's readiness
barriers and the units' own `ExecStartPre` gates keep working. That was the
requirement and no engine needed persuading.

**The TTS check is in our own wrapper, not a proxy.** `run_server.py` imports the
upstream `openai_server`, decorates its `app`, and calls `main()` — so it holds
the FastAPI app before uvicorn serves it, and a middleware fits there. The
brief's fallback was a proxy; it is not being taken, because a proxy would add a
hop to a path task 19 measured at 20 ms on the robot's live speech.

The middleware is **inert while `TTS_API_KEY` is unset**, which is what made it
safe to land while the engine is serving the robot. Nothing changes until Part
D's restart.

### The STT WebSocket, and why the client sends the key twice

`docs/api.md` says "send `Authorization: Bearer <key>` to `/v1` routes (WebSocket
clients may use `?api_key=<key>`)". The engine's own browser playground, in the
binary's strings, uses the **header on HTTP and the query parameter on the
socket** — a browser cannot set a header on a WebSocket, so the query parameter
is the form the server certainly accepts on the upgrade. Whether the header is
also honoured there is stated nowhere and cannot be tested without restarting
STT with a key, which Part A does not do.

So the brain sends both. Guessing one and being wrong fails a cutover on the
robot's live speech path; sending both cannot, and it is the same secret over
the same connection either way. **Part D will show which one the server actually
checked** — that is the observation to make while the window is open.

## Part B: the brain's clients

`BRAIN_VOICE_STT_KEY` and `BRAIN_VOICE_TTS_KEY`, read in
`gateway_voice/config.py`, carried by `stt.py` and `tts.py`. Empty means send
nothing, so the local arm and this box before the cutover are unchanged. Twelve
tests in `tests/rules/test_voice_keys.py`, including a stub that refuses without
the header and accepts with it, and one asserting an empty key sends no header
at all.

### Tier B has no environment path, and that blocks Part D step 1

The brief asked which environment name the app reads the gateway key from. **There
isn't one.**

- `TierConfig.api_key` exists and `gateway.py:981` does send
  `Authorization: Bearer` when it is set.
- `GatewayConfig.from_mapping` can populate it from `gateway.tier_b.api_key`.
- **Nothing calls `from_mapping`** except one contract test.
- `app.py:742` builds `TierConfig(base_url=..., served_model_name=...)` and no
  key, and `app.Config` — "every knob this process reads at startup" — has no
  key field at all.

So Tier B's key can be set on the engine but the brain has no way to send it.
Part D step 1 restarts Tier B with a key and then expects the brain's Tier B
calls to succeed; they would fail closed until this exists.

**Done, at the planning session's request after this was reported:**
`Config.tier_b_key` reads `BRAIN_TIER_B_KEY` and is passed to
`TierConfig(api_key=...)`. Empty means the gateway sends no `Authorization`
header at all (`gateway.py:_headers`), so a local, unkeyed Tier B is unchanged.

No `BRAIN_TIER_A_KEY` was added. Tier A runs on `gx10-1` itself, on loopback,
and has nothing to authenticate to; an unused field would be a knob that has
never been exercised. When it needs one it is the same two lines.

**And it changed Part D's order.** The finding underneath it — that every engine
ignores a key until it is configured to check one — means the brain can take its
keys *first*, harmlessly, against engines that are still unkeyed. The planning
session re-ordered the cutover accordingly: `gx10-1`'s brain restarts first with
all three keys in `brain.env`, then each engine restarts with its own, verified
before the next. The brief's original order would have spent a fail-closed
minute on every engine.

## Part C: the keys and the overlays

Three independent `openssl rand -hex 32` keys in
`~/.config/hexapod/speech-box.env`, mode 600 — independent so that compromising
one engine does not hand over the other two.

**It cannot be committed**, twice over: the path is outside the repository (`git
check-ignore` refuses it as "outside repository", which is the stronger
guarantee), and `speech-box.env` is now in `.gitignore` by name so a stray copy
inside the tree is ignored too. Verified both ways. **No key value appears
anywhere in the repository, `bench/22/`, `docs/` or `deploy/`** — checked by
`git grep` and `grep -r` for each of the three values before every push.

### Making "no key file" mean "no key" rather than "broken command line"

Each unit reads the file with `EnvironmentFile=-`, optional, so a box without it
starts keyless rather than failing. Two of the three needed care:

- **Tier B carries no `--api-key` flag at all.** vLLM reads `VLLM_API_KEY` from
  the environment and filters an empty one out, so both states work with no
  conditional. `--api-key ${VAR}` would have left a flag with **no value** when
  the file is missing, and vLLM would have eaten the next argument as its key.
- **STT carries the whole flag in one variable**, `$STT_API_KEY_ARG`, unquoted,
  because NeMo-Speech.cpp has no environment variable for its key. systemd
  splits an unquoted `$VAR` on whitespace and yields zero arguments when empty.

**Verified with `systemd-run`, not assumed from the documentation:** key present
gives `argc=2` (`[--api-key]`, `[deadbeef]`); empty gives `argc=0`; unset
entirely gives `argc=0`. `systemd-analyze --user verify` is silent on all three
overlays.

`daemon-reload` was **not** run: it re-reads every user unit, and Parts A to C
touch none of the three. The linked overlays therefore still show their old
`ExecStart` to `systemctl show`; Part D reloads as its first step.

### The transfer

`bench/22/key-transfer.md`. **Neither box can reach the other over SSH** — this
box is refused by `gx10-1` (publickey), and this box's `authorized_keys` holds
exactly one key, Ryan's laptop's. So the brief's fallback is the live path: one
command on Ryan's laptop, `scp -3` between the two boxes, then `chmod 600` on
`gx10-1` because `scp` preserves neither mode nor ownership.

### One consequence worth naming

`run_server.py` is one of the three files `models.lock` records with a sha256,
and editing it made `check-models.sh --full` fail with "do not start them" —
the guard working exactly as designed. Its hash **and its size** were updated in
`deploy/models.lock`, `deploy/gx10-2/models.lock` and both places in
`deploy/models.md`, and the prose row that called the file "verbatim" no longer
does, because it is not. 76/76 files verify again. No unit's start was blocked in
the meantime: STT checks only `--label stt-`, and TTS checks the image id.

## Part D: waiting for a window

Not started. It restarts engines on the robot's live speech path and runs only
on a window the planning session names. Before it can:

1. **`BRAIN_TIER_B_KEY` must exist in the brain** (above), or step 1 fails.
2. The key file must be on `gx10-1` and its three `BRAIN_*` lines in
   `brain.env`.
3. `systemctl --user daemon-reload` on this box, so the overlays' new
   `ExecStart` is what starts.

## Files changed outside this task's list

| File | Change | Why |
|---|---|---|
| `brain/src/brain/app.py` | two `api_key=` kwargs for the voice clients, and `Config.tier_b_key` + the `TierConfig` kwarg for Tier B | the clients are inert without them; the Tier B half was added at the planning session's request after Part B reported it missing. One existing line was reformatted from one line to five to take the new kwarg — the only non-additive edit in this task |
| `deploy/models.lock`, `deploy/gx10-2/models.lock`, `deploy/models.md` | `run_server.py`'s hash and size | the brief told this task to edit that file; leaving four stale records of it would be worse |
| `.gitignore` | `speech-box.env` | so a stray copy inside the tree cannot be committed |
