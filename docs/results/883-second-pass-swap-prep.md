# 883: the second listen's swap to Cohere Transcribe 2.0 -- measured through HTTP, made land-ready

Brief 883, gx10-2, 2026-12-07 20:27-20:50Z. Serves `docs/architecture/personality.md` 2.5 (the second listen).
Begun as branch-only preparation; on Ryan's word mid-run (decision 376, "ok let's do the swap") it became the LANDING
of the swap's code. This branch (`review/883`) installs, links and starts no unit and touches no `brain.env`: the unit
work and the env switch are planning's, after it lands. **No audit row in personality.md changed** here; the 2.5 row
moves when the swap is live. gx10-1 was only
read (`ssh ryan@192.168.88.1 'python3 -I -'`, store `?mode=ro`). Scripts are in `bench/883/` and the raw data in
`bench/883/raw/`. Neither holds any audio.

**Verdict.** Served the way the robot would call it, the candidate answers every clip inside the 400 ms deadline: 1000
of 1000 through HTTP, p50 131 ms, p95 211 ms, and the slowest clip took 397 ms. Cold start is 29.4 s. It costs
4,743 MiB of GPU (+3.6 GiB over Parakeet v2), and it made no connect. The swap is one sequence (end of this file).

## (1) Served, and measured through HTTP

**Form: in-process, not vLLM.** vLLM serves this model only from `CohereLabs/cohere-transcribe-2.0-vllm`, which has its
own weight layout, its own image tag (`vllm/vllm-openai:cohere-asr-v2`) and needs `--trust-remote-code`. Neither vLLM
on this box registers `CohereAsrV2ForConditionalGeneration`. Both `vllm/vllm-openai:qwen38-flash-next` and
`hexapod-vllm-audio:v0.28.0` list only the 03-2026 `CohereAsrForConditionalGeneration` (checked with
`docker run --network none ... python3 -c "from vllm.model_executor.models.registry import _VLLM_MODELS"`). So the
weights stay as 881 pinned them, and the server is `deploy/gx10-2/cohere-asr/serve.py`. It exposes the live second
listen's routes: `/health` unkeyed (it binds only after load and warm-up), `/v1/models` keyed (`data[0].id` =
`cohere-transcribe-2.0`, which 710b's read records on the row), and `POST /v1/audio/transcriptions` keyed. The POST takes
multipart `model` (ignored, as NeMo-Speech.cpp ignores it), `file` and optional `language` (default `en`; any value
outside the model's 14 gets a 400), and answers `{"text"}`. One inference runs at a time.

**Pins** (881's): `CohereLabs/cohere-transcribe-2.0` @ `48365bd792a8542f8a833ee468c261106a9dc80d`. Its
`model.safetensors` is 4,294,823,566 bytes, and its sha256 `fa297096...19e30` matches the hub's `x-linked-etag` and
881 (`raw/model.sha256`). The library is transformers git `4d3c8dcf9064055d92f5ff36b6b5e25706cb79c0` (5.28.0.dev0;
codeload tarball sha256 `c5fb446c...57fd6`), with huggingface-hub 2.6.0, tokenizers 0.23.3, and hub's own requirements
httpx2 2.18.1, hf-xet 1.8.0 and click 8.5.1. The overlay is installed with `uv pip install --target` and has no
`kernels`. The image is 881's `faster-qwen3-tts-dgx-spark:local-u026` (torch 2.14.0+cu130). Weights and code were
fetched once, before the run and apart from it, with `curl` and no token (the repo is not gated). The first try failed
at import because hub 2.6.0 needs `httpx2` (`raw/run_all-first-try-failed.log`), so it was added and the run made again.
`deploy/gx10-2/cohere-asr/fetch.sh` repeats that fetch for the swap.

**Run:** `bench/883/run_all.sh` -> `guard_run.py` (881's guard around `tools/benchguard.py`). It refuses unless his last
voice turn is at least 600 s old, and it stops the container by exact name at his onset or when MemAvailable falls under
16 GiB. The container is `docker run --network none` with every offline flag (`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`,
`HF_HUB_DISABLE_TELEMETRY`, `DO_NOT_TRACK`, `USE_HUB_KERNELS=NO`). Weights, overlay, code and clips are mounted
read-only, and host `strace -f -e trace=%network,%file,execve` wraps the whole container. The server is bound to
**127.0.0.1:18897 inside the container**. Under `--network none`, loopback is the only interface; the consumer's
address 192.168.88.3 does not exist in the container, and binding it would mean a network. The unit binds
`${HEXAPOD_BIND_ADDR}`. `bench/883/launch.py` POSTs every clip of the ring copy `/home/ryan/bench-archive/883/clips/`
(1000 WAV, 2026-12-06T03:10:23Z to 2026-12-07T20:03:10Z). Each request carries `second_pass._post`'s body plus the 883
switch's `language=en` field and a bench key that is made in-process and never printed. All live engines were serving
throughout (second pass, streaming STT, D3, Tier B, TTS). The run lasted 20:33:31-20:36:21Z, and the guard did not stop it.

| HTTP, all 1000 clips | n | p50 ms | p95 ms | max ms | over 400 ms |
|---|---|---|---|---|---|
| < 2 s | 327 | 106.7 | 150.2 | 236.2 | 0 |
| 2-4 s | 319 | 129.9 | 181.9 | 296.0 | 0 |
| > 4 s | 354 | 158.5 | 245.7 | 396.9 | 0 |
| all | 1000 | 130.7 | 211.3 | 396.9 | 0 |

Command: `python3 -I bench/883/stats.py <run> <clips>` -> `raw/stats.txt`. Against 881's in-process B (all 1000: p50
92.6, p95 159.5, max 298.7), HTTP and the server add about 38 ms at p50 and 52 ms at p95. The timings were taken under
strace, which taxes every syscall the HTTP path makes, so they are an upper bound. **Named:** the slowest clip (>4 s)
came in 3 ms under the deadline. A long clip may sometimes miss it, and then it fails open to the first listen.

- **Cold start:** 29.4 s from `docker run` to the first 200 on `/health` (load 27.2 s, warm-up of three noise clips
  1.8 s). The first timed request after ready took 156 ms (`raw/launch.json`, `raw/server.log`).
- **HTTP shape checked:** `/health` 200, `/v1/models` 401 unkeyed and 200 keyed, POST 401 unkeyed, `language=xx` 400.
- **GPU memory:** 4,743 MiB for the container's process, the most of `nvidia-smi --query-compute-apps` sampled every
  5 s (`raw/watch.log`). torch reports reserved 4,456 MiB at ready and 4,510 MiB at the end. The live second pass is
  1,069 MiB, so the swap costs +3.6 GiB. MemAvailable was lowest at 30.9 GiB, against the 16 GiB floor.
- **Connect:** no connect. The only connects were the bench client to its own server, all 1,448 of them to
  127.0.0.1:18897; the CUDA driver's `/tmp/nvidia-mps/control` and the uid lookup's `/var/run/nscd/socket`, both
  ENOENT; and no AF_INET6. Every send was on loopback TCP. Writes outside /work stayed in the container's own layer
  (the hub's symlink probe in /tmp, made and removed; `/tmp/torchinductor_ubuntu`; `/tmp/perf-59.map`; `/dev/shm/sem.*`,
  unlinked) or were GPU nodes. This is the same pattern as 881's B. Command: `python3 -I bench/860/tally_writes.py
  strace.log /work/` (origin/review/881) -> `raw/tally.txt`; the strace is `raw/strace.log.gz`.

## (2) The draft on review/883

- `deploy/gx10-2/stt-second-pass-cohere.service`: a NEW file, not linked into `~/.config/systemd/user` by this branch.
  Weights at `/home/ryan/build/cohere-transcribe-2.0/48365bd792a8542f8a833ee468c261106a9dc80d/` (files read-only),
  library at `/home/ryan/build/cohere-transcribe-2.0/overlay-tf-4d3c8dcf/` (both moved from the bench dir after the run,
  sha re-verified by `fetch.sh`). The container
  runs `--network host` with the server's own bind to `${HEXAPOD_BIND_ADDR}:18807` (stt-granite's mechanism; never
  0.0.0.0) and `--memory 12g` as a guard. It sets every offline flag. Weights (@48365bd7) and the overlay (4d3c8dcf) are
  mounted `:ro`. The key is forwarded bare (`-e STT_API_KEY`), so it is never on an argv. A pre-start checks the weights
  size, and the readiness check asks for `/health`, then 401 unkeyed, then 200 keyed. It has `Restart=always` and no
  `Requires=`. The server itself refuses to start without `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and a key.
- **The client's switch, set to the candidate:** `BRAIN_VOICE_SECOND_PASS_LANGUAGE` (`VoiceConfig.second_pass_language`)
  adds a `language` form field; 710 found the live model cannot be asked for English, this one can, and its card says
  to ask on clips under 4 s. Set EMPTY, `second_pass.post_for` returns `_post` itself (the old bytes; task 285's
  five-required-parameter pin holds for both). Both `transcribe` calls in `session.py` (the commit and the speculative
  start) send through `post_for`. Since decision 376 the gateway's DEFAULTS are the candidate:
  `second_pass.CANDIDATE_URL` `http://192.168.88.3:18807/v1/audio/transcriptions`, `CANDIDATE_MODEL`
  `cohere-transcribe-2.0`, `CANDIDATE_LANGUAGE` `en`; `MODEL` `parakeet-tdt` stays as the way back. gx10-1's
  `brain.env` names `:18804`/`parakeet-tdt` explicitly today, so the landing alone changes only the language field the
  live Parakeet receives (NeMo-Speech.cpp reads and ignores it, 710); the swap is the env lines below.
- **710's refusals kept:** a non-Latin answer is still refused, and an empty or late second listen still leaves the
  first standing. `transcribe` is unchanged.
- **Tests:** `tests/rules/test_883_the_second_listen_swap_is_prepared.py` has 14 tests. 10 were seen red before the
  draft: the switch's five, and the unit and server five, with `serve.py` set aside for that run. After decision 376,
  `the_switch_is_set_to_the_candidate_by_default` and task 285's two default tests in `test_second_pass.py` (now
  pinned to `CANDIDATE_MODEL`) were seen red, then green. One more,
  `a_reply_later_than_the_deadline`, also failed on the first run, but the fault was in the test: `asyncio.run`
  joins the abandoned worker thread, so the test now times the turn inside the loop. Three test behaviour that
  already existed (the empty answer, the late answer, the non-Latin answer, each on the candidate's id) and passed
  before and after. `test_302`'s AST census now reads `_send`, with the one added condition (`language`, a question
  about the request, not about speech). Second-pass families (the 25 `tests/rules` files that name the second pass) and the seam run (all of `tests/rules` plus `tests/test_census.py`, `test_box_census.py`, `test_661b_the_seam_set.py`, `test_no_outbound_sockets.py`, `test_benchguard.py`, `tests/deploy`): 15,211 passed, 25 skipped, and 1 failed, `test_710`'s row assertion that the default model is `MODEL`. It now names `CANDIDATE_MODEL`.

## (3) The 20 empties on capped clips (881's 20 of 156)

881's committed raw holds per-clip texts only for his 313 turns and the non-speech groups, so the 10.0 s clips were
read from this run. It used the same weights and library and went through HTTP, on the 883 copy of the ring, and it
gives the same count: **20 empty of 156 clips at 10.0 s.** Each clip was joined to its live `turn_marks` row by
`clip_path`: 156 of 156 joined (`bench/883/read_capped.py` + `marks_capped.py`, `raw/capped.txt`, `raw/capped.json`).

| 10.0 s clips | empty (20) | read (136) |
|---|---|---|
| bound `no_onset` (the VAD never opened) | **20** | 123 (13 are `onset` turns of 10 s) |
| head within 10 dB of the clip's peak (the cut lands mid-sound) | **1** | 40 |
| >= 2 s before the first loud frame (silence at the head) | **2** | 6 |
| share of 20 ms frames within 20 dB of peak | 0.51 | 0.78 |
| live VAD peak, median (>= 0.5) | 0.27 (5) | 0.48 (66) |
| first listen's words, median (<= 2 words) | **2 (12)** | 5.5 (6) |
| live Parakeet v2 also empty | 6 | 5 |

**What they have in common** is not what the brief expected. The cap almost never cuts mid-word: the head is quiet in
19 of 20. Silence at the head is rare too (2 of 20). What the 20 share is a few words in ten seconds of room sound. All 20
are `no_onset` clips where the VAD never opened (median peak 0.27). The first listen heard one or two words in 12 of them
("Hello.", "Yeah?", "Up.", "I.", "Good morning."). Parakeet v2, live, was empty on 6 of the same 20. So the candidate
reads a short utterance in a long, mostly non-speech clip as nothing; it does not lose words at the edge.

**Does the live path send a capped clip? Yes.** In `second_pass.UtteranceBuffer.seal`, when frames were scored and no
onset was marked, the head is dropped to the last `MAX_NO_ONSET_CLIP_S` = 10.0 s. `session._maybe_second_pass` then
calls `transcribe` on that clip, and only the `SOURCE_NO_SPEECH` branch (no streaming text AND a VAD peak under the
threshold) declines to send. Every one of the 156 joined rows made a request (`stt_source` `second_pass` 145,
`second_pass_error` 11), and none was `second_pass_no_speech`. On a swap, each of these 20 would answer empty. The
gateway then keeps the first listen's text (`SOURCE_ERROR`, pinned by
`test_a_clip_the_candidate_returns_empty_leaves_the_first_pass_standing`), which is no worse than today on the 6 that
Parakeet also left empty.

## The swap, as one sequence (after review/883 lands; planning does the unit work)

```
git -C /home/ryan/repos/Hexapod pull --ff-only \
 && /home/ryan/repos/Hexapod/deploy/gx10-2/cohere-asr/fetch.sh \
 && ln -s /home/ryan/repos/Hexapod/deploy/gx10-2/stt-second-pass-cohere.service ~/.config/systemd/user/stt-second-pass-cohere.service \
 && systemctl --user daemon-reload && systemctl --user enable --now stt-second-pass-cohere.service \
 && curl -sf -m 2 http://192.168.88.3:18807/health \
 && ssh ryan@192.168.88.1 'cd ~/Repos/Hexapod && git pull --ff-only \
   && python3 tools/brain_env_set.py --secret BRAIN_VOICE_SECOND_PASS_URL http://192.168.88.3:18807/v1/audio/transcriptions \
   && python3 tools/brain_env_set.py BRAIN_VOICE_SECOND_PASS_MODEL cohere-transcribe-2.0 \
   && python3 tools/brain_env_set.py BRAIN_VOICE_SECOND_PASS_LANGUAGE en \
   && python3 tools/restart_ordered.py'
```

`fetch.sh` only verifies (the weights and library are already at their paths). `enable --now` returns once the
unit's own readiness check has passed: `/health`, then 401 unkeyed and 200 keyed on `/v1/models`. Cold start is about
30 s. The brain on gx10-1 picks up the swap at its ordered restart (`restart_ordered.py`); no gx10-2 unit restarts.
`BRAIN_VOICE_SECOND_PASS_DEADLINE_MS` stays 400. Health after: gx10-1 `/health.voice.second_pass_served_model` reads
`cohere-transcribe-2.0`, and the first voice row's `second_pass_model` says the same. Until that row exists, it is
"landed, unproven". **Way back:** URL `:18804`, MODEL `parakeet-tdt`, LANGUAGE empty, and `restart_ordered.py`.
`stt-second-pass.service` (Parakeet v2) is never stopped by any of this. `--secret` is needed only because
`brain_env_set.py` treats any `_URL` key as credential-shaped.

## Not done / open

- The unit itself was never started: no live unit was touched. Its server was run only under `--network none`, from the
  bench dir's paths, never with `--network host` from the stable paths.
- The timings are under strace, and the LAN hop from gx10-1 is not in them.
- 20 empty capped clips is one run; dither in the feature extractor makes a rerun differ slightly.
