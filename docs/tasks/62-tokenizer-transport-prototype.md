# Task 62: author a tokenization transport comparison

Box: gx10-2. Use Sol. Results: `docs/results/62-tokenizer-transport-prototype.md`.
Author-run prototype and checks: `bench/62/gx10-2/`. GX1 executes live measurement
under Task61; GX2 never sends requests to GX1 or changes the other box.

Read Task61 and the existing counter in brain/src/brain/context/tokenizer.py.
The counter currently constructs a new httpx.Client for every POST. Author a
bounded benchmark adapter comparing that behavior with scoped client reuse,
without editing production code. Reuse the actual counter/calibration logic;
inject transport/client construction in a narrowly scoped, restored adapter or
another explicit dependency mechanism. Prevent accidental global changes or
client close/leak problems; no persistent monkeypatch survives a case.

Author and RUN offline tests on GX2 with an existing environment and mocked
HTTP transport. Prove identical request bodies/token counts for tools on/off,
thinking on/off, system-only rejection, plain calibration fallback, repeat
calls, Unicode and boundary-sensitive text. Include deliberate wrong counts,
wrong tool/thinking shape and omitted calibration as failing controls. Verify
shared clients close exactly once and fresh clients retain their old lifecycle.
If threading is used, test independent counters/calibration state and cleanup.

Use Task60's coherent public fixture without shrinking it. Supply a dry-run
command that enumerates the exact known API payload shapes, pair schedule,
initialization versus steady measurements, request/time ceiling and output paths.
Show this dry run and failing controls in results before publishing the artifact
for GX1. The total Task61 tokenization allowance is250 POSTs, so fit all setup,
calibration and repeated measured pairs within it. Do not assume each counter
invocation sends only one POST. Body/count parity is required; return time alone
does not establish production turn savings because alignment is mostly off-path.

This is offline authoring only on GX2: no live model, STT/TTS/TierB requests,
new engine, service/runtime/dependency changes, other-box access, Pi, external
tool actions, docker exec, third-party clone changes, secrets or model/cache
deletion. Use existing uv environment without synchronization or installs.
Tmpfs for temporary work; small sanitized text evidence under bench; direct
interpreter and bounded memory/time for checks. Never pattern process control.
No production source edits. Inspect standing instructions, preserve unrelated
files, normal safe git sync allowed. Send planning artifact hashes and actual
offline results; coordinate before committing/pushing intended files. Do not
wait for Ryan's interaction. A benchmark-only transport finding is not a
production optimization until GX1's controlled measurement and review.
