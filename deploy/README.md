# deploy/ — engine container artefacts

This file indexes the artefacts for the **live engine container
`qwen38-flash`** on gx10-1 only. The systemd units, model manifest and the
other files in this directory are not listed here.

- **`qwen38-flash-serve-loopback.patch`** — one line in the read-only clone's
  `scripts/serve.sh:141`: publishes the engine on `127.0.0.1:18300` instead of
  `0.0.0.0`/`[::]`, because `/inference/v1/generate` needs no key and one POST
  on it from the house LAN kills the engine (task 50 Part H, a 9m58s outage).
  Authorised by Ryan 2026-09-20 07:16Z. `sha256`-guarded against upstream
  `bd60fcb`. **Does not affect the running container** — `serve.sh` did not
  start it; use the recreate script below.
- **`qwen38-flash-recreate.sh`** — recreates the live container with that
  loopback binding and `--enable-mm-embeds`, and nothing else changed. Every
  value is read from `docker inspect qwen38-flash`, **not** from `serve.sh`,
  whose defaults differ on six of them. `DRY_RUN=1` prints the assembled argv,
  diffs it against the live container, and starts and removes nothing.
- **`qwen38-flash-ple-mmap-nvfp4.patch`** + **`qwen38-flash-nvfp4-ple.Dockerfile`**
  — task 41 Part B: the packed-NVFP4 n-gram loader, applied as a one-layer
  overlay on the running image.
- **`qwen38-flash-video-embeds-chat-utils.patch`** +
  **`qwen38-flash-video-embeds-qwen2-vl.patch`** +
  **`qwen38-flash-video-embeds.Dockerfile`** — task 53 D.2: the `video_embeds`
  chat content part (331 inserted lines in vLLM's `entrypoints/chat_utils.py`:
  ten sites, plus an API-server validator and a `_get_video_embeds_data` that
  **builds** the engine-side shape instead of letting `_detect_field` guess it —
  a wrong guess reaches EngineCore and kills the engine, which cost gx10-2 137 s
  on 2026-09-20. The part is dict-only: `video_embeds` + `video_grid_thw` +
  `timestamps`, no bare-base64 form) and the one `embedding_fields["video"]` key
  (`"timestamps": "metadata"`, `model_executor/models/qwen2_vl.py`) without
  which an embeds request dies with a `KeyError` inside prompt-update rather
  than being rejected at the boundary. Unlike the two patches above, these
  files are **not in the read-only clone at all** — vLLM arrives prebuilt in
  the image — so the BASE blocks pin the **image** (`sha256:92f31d96618b…`,
  vLLM `0.1.dev20073+g8e685d198`) rather than upstream `bd60fcb`. The
  Dockerfile is COPY-only and guards **both** sha256s before applying either.
  **Written, verified on /dev/shm copies, and NOT built**: the amended pair
  needs a rebuild and a second announced recreate. The 0.28.0 twin is gx10-2's
  `deploy/tier-b-0.28.0-video-embeds-*.patch`, proven end to end there; the two
  are not interchangeable, and the eleven behavioural divergences between them —
  re-diffed against their newest pair at `8056ce8`, each marked STILL STANDS /
  FIXED THERE / PARTLY FIXED — are listed in this patch's header under WHERE
  THIS DIVERGES FROM gx10-2's DIFF. The accepted embeds width is
  `out_hidden_size × (1 + len(deepstack_visual_indexes))`, the same expression on
  both boxes. `bench/53/gx10-1/D2-parser-controlflow-test.py` drives both
  parsers off-engine against eight input types and is seen to fail on a mutant.
