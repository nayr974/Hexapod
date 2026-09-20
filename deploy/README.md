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
