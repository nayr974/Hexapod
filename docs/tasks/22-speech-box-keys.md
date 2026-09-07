# Task 22: keys on the speech box

For the worker on `gx10-2`. Task 19 ended with `gx10-1`'s brain using this
box's STT, TTS and Tier B for every turn (first audio 1.99 s and 2.46 s
against 2.96 s and 4.03 s local; underruns a quarter to a tenth), so the
three engines on `10.0.0.46` are now the robot's speech path and the
exposure task 17 Part C recorded is the standing state: transcription,
synthesis in Ryan's cloned voice and an open language model, reachable by
anything on the home Wi-Fi. This task puts a key on each, carries it in
the brain's clients, and stages the cutover so that the robot loses
speech for one engine restart at a time and only at a moment the planning
session names.

The rule that governs it: this box is in the speech path. Parts A to C
are scoping, code and preparation and restart nothing. Part D is the
cutover and runs only on a window from the planning session, engine by
engine. `CLAUDE.md`'s secrets rule applies throughout: the keys live in
`~/.config/hexapod/speech-box.env` on this box, mode 600, gitignored, and
never in a commit, a log, a results file or a message.

Results go to `docs/results/22-speech-box-keys.md`. Raw output under
`bench/22/`.

## Part A: what each engine can do on its own

1. Tier B (vLLM 0.28.0): `--api-key`, which the OpenAI-compatible server
   checks as a bearer on every route except `/health`. Confirm the flag
   and which routes it leaves open, from the installed version's help and
   one probe on a scratch port with the GPU untouched (a second vLLM must
   not start on this box; read the source or the help instead of
   launching).
2. STT (NeMo-Speech.cpp): the engine's own start-up warning names
   `--api-key` and TLS. Read how it presents the key on the websocket
   (`Authorization: Bearer`, a query parameter, or a first message) from
   its source or help; record the exact form the client must send.
3. TTS (`deploy/tts-qwen3-vc/run_server.py`, our own wrapper around
   faster-qwen3-tts): if the server is ours, a bearer check on every
   route except `/health` is a few lines in it; if the check has to live
   in the upstream package, say so and put a token-checking proxy in front
   instead (a small asyncio or `aiohttp` proxy in the repository, bound to
   `10.0.0.46` with the engine moved to loopback). Prefer the engine's own
   check; a proxy is the fallback and adds a hop to a path task 19 just
   measured at 20 ms.
4. For each: what an unauthenticated caller gets after the change
   (status code, body), and what `/health` still says, so task 19's
   readiness barriers keep working without a key.

## Part B: the brain's clients

`brain/src/brain/gateway/` already carries `api_key` per tier and sends
`Authorization: Bearer`; find the environment name the app reads it from
(`brain/src/brain/app.py`, the gateway config) and record it. The voice
clients do not: `brain/src/brain/gateway_voice/stt.py` and `tts.py` gain
a key each, read in `config.py` from `BRAIN_VOICE_STT_KEY` and
`BRAIN_VOICE_TTS_KEY` (empty means send nothing, so the local arm keeps
working unchanged), sent in the form Part A found. Tests with a stub that
refuses without the header and accepts with it, for both, and one that
shows an empty key sends no header. These three files are yours for this
task; task 21 on `gx10-1` does not touch them. Rebase before every push.

## Part C: the keys and the overlays

1. Generate three keys with `openssl rand -hex 32` into
   `~/.config/hexapod/speech-box.env` on this box, mode 600, one line per
   engine, plus the three `BRAIN_*_KEY` lines `gx10-1`'s `brain.env`
   needs with the same values. Confirm with `git check-ignore` that the
   path can never be committed, and grep the repository and `bench/22/`
   for any of the three values before every push.
2. `deploy/gx10-2/` overlays read the key file through `EnvironmentFile`
   and pass each engine its key; the shared units are untouched.
   `deploy/gx10-2/README.md` gains the exposure paragraph's replacement:
   what is now required, what stays open, and where the keys live.
3. How the keys reach `gx10-1`: this box does not push secrets through
   the planning session. Record the one command Ryan or `gx10-1`'s worker
   runs (`scp ryan@10.0.0.46:~/.config/hexapod/speech-box.env` to the
   same path there, if the SSH key on `gx10-1` reaches this box; else
   Ryan copies the six lines by hand), and stop.

## Part D: the cutover, on a window

Only when the planning session names the window, and in this order, one
engine at a time, with the brain on `gx10-1` restarted by its own worker
after the keys are in its `brain.env`:

1. Tier B first (the brain's ambient calls fail closed and the floor
   classifier has a solo bypass, so a minute without Tier B costs no
   speech). Restart the unit with the key, confirm `/health` open and a
   keyless completion refused, then the brain's Tier B calls succeeding
   from the ledger on `gx10-1` (its worker reports it).
2. TTS, then STT, the same way; each restart costs the robot speech for
   the unit's start time (task 17 Part B: TTS 40 s, STT 2 s) plus the
   STT engine's stop (task 19 recorded the SIGKILL at 60 s; if task 21
   has landed its `ExecStop`, use it).
3. After all three: one full turn from `gx10-1`'s harness through the
   keyed path, and a keyless probe of each port from this box refused.
   Record every step with its time.

## Acceptance

- Part A's per-engine mechanism and refusal recorded; `/health` open on
  all three.
- Part B's clients with tests; `make test` and `make lint` clean.
- Part C's key file in place, gitignored, the overlays reading it, the
  README updated, the transfer command recorded; no key anywhere in git.
- Part D done on its window with times, or recorded as waiting for it.

## Ryan's parts

- Copy the key file to `gx10-1` if the SSH path does not exist, when the
  planning session asks.

## Out of scope

TLS (the LAN is Ryan's and the head link is a cable; a certificate story
is Phase 5's), binding on any address but `10.0.0.46`, the wired port,
the pair and the cable, and any engine or model change. If something
blocks a step, record it and continue.
