# bench/56/gx10-1: task 56's harness

- `engine_bench.py` is the harness. The spec is `docs/tasks/56-engine-bench.md`; the module docstring gives the keep rule and the seal.
  Run it under the repo venv, because only item 5 needs `websockets`:
  `/home/ryan/Repos/Hexapod/.venv/bin/python bench/56/gx10-1/engine_bench.py --arm D --block 800 --boot-log FILE --identity FILE [--flood-clips /var/tmp/t56-clips/clips.json]`.
  `--dry-run` prints the plan and makes no network call (every socket goes through `_guard()`).
  `--summarize DIR[,DIR...]` rebuilds the table from raw files.
- `build_flood_clips.py` builds distinct, never-sent 8-frame clips for item 4. It spends nothing and must run under
  `/home/ryan/venvs/perception-faces/bin/python`. It writes to `/var/tmp/t56-clips`, not under `bench/`.
  The archive has 118 candidates, and one arm needs about 25 to 35 describes.

A run writes these files to `arm-<ARM>-<UTC>/`:

- `raw.jsonl`: every request with every field.
- `flood.jsonl`: the describes.
- `clip-spend.jsonl`: each clip marked spent BEFORE it is sent. The same mark also goes to `clip-spend-56.jsonl` here.
- `load.tsv`: the box and the engine sampled at 1 Hz.
- `meta.json`
- `prefix.txt`
- `answers/`: item 6, every reply verbatim.
- `summary.md` and `summary.json`

Things the operator carries forward:

- Clip spends are not written into `bench/53/clip-ledger.md` automatically. Transcribe them into it.
- Item 5 is a /robot TEXT session. It cannot produce the results 46 eos, attach or first-audio legs, and the summary says so per arm.
- The item 5 turns write `turns` rows under their own `bench-56-*` session.
