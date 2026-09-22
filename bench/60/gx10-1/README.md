# Repeatable conversation benchmark v1

Read MANIFEST.md and `docs/tasks/60-repeatable-conversation-benchmark.md` first.
The task's measured record is `docs/results/60-repeatable-conversation-benchmark.md`.
No scripts call the robot, STT/TTS, or execute external tools.

- `suite.py`: immutable public scenario definitions, production `_body` reuse,
  strict objective checkers. `fixture.json` contains frozen full bootstrap and
  coherent histories; `freeze.json` retains actual token counts and body hashes.
- `checks.py`, `swap_checks.py`: offline SSE/oracle/restoration failure controls.
- `run.py --out NEW_ABSOLUTE_DIRECTORY --label FRESH_NAMESPACE`: frozen144-request
  HTTP schedule, no retries; refuses an existing output directory. Use a unique
  label for every run on a boot. Re-tokenize the rendered namespaces and record
  paired equality before generation; `freeze.py` demonstrates that procedure
  and refuses to overwrite existing frozen artifacts. Do not reuse engine0/1
  on the same boot and call it fresh cache. Never flush production cache.
- `isolated.py --out NEW_TMPFS_DIRECTORY`: offline actual brain-component path.
  `--real` requires announced inactive producers and the same read-only safety
  checks. It has a10-request ceiling and own Store/OnsetWriter. `reseal_check.py`
  separately covers the actual reseal path with mocked counting/generation.
- `window.py` and `swap.py`: dry-run by default. `--execute --expected-head SHA`
  requires the exact named independent systemd user SERVICE and protocol gates.
  Run only after planning announces the concrete window. See dry-run JSON and
  MANIFEST for unit names, ceilings, exact retained IDs and ExecStopPost restore.
  Never run through an unsupervised shell or scope. A failed restore is an active
  recovery condition; do not declare completion or launch duplicate boot actors.
- `analyze.py RAW_DIRECTORY --out NEW_ANALYSIS_DIRECTORY`: request/pair counts,
  exclusions, paired descriptive uncertainty and objective results, no inference.
- `compare.py CURRENT_DIRECTORY BASELINE_DIRECTORY --out OUTPUT.json`: fixed
  protocol comparison. Initial warm-cache matching is required; later cache is
  a reported treatment outcome. Individual quality/cache exclusions remain.
- `blind.py --current ROWS.json --baseline ROWS.json --out NEW_DIRECTORY`:
  shuffled opaque conversations and separate mapping. Supply full shared fixture
  context with the package: the original abbreviated facts omitted provisional/
  equipment wording; the independent review preserves and resolves that omission.
  Keep mapping hidden until review is recorded. No model requests occur here.

Use `/home/ryan/Repos/Hexapod/.venv/bin/python3`, PYTHONDONTWRITEBYTECODE=1 and
OPENBLAS_NUM_THREADS=1. Existing environment only; no dependency installation.
All sizeable scratch belongs under `/dev/shm`; retain small completed text/JSON
under bench. Whole offline tests ran once before current hold; do not rerun the
broad suite beside the engine without resolving the recorded watchdog headroom
incident. The task's memory guard observes both free and available memory.

This suite makes single complete requests and fixed assistant continuations.
It does not measure actual first-clause-aborted production request1, acoustic
latency, seq8 throughput, or accepted-prefill cancellation. Those limitations
are not silently filled by natural robot conversation. Offline/real component
tracks establish local admission/deferred-work behavior separately.
