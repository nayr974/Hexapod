# 298: 283's Makefile test reads the default it is run under, so every LIGHT receipt is red

**Serves `docs/architecture/personality.md` section 13** (conventions: the receipt is the instrument every landing is read by). Box: **gx10-1** (the box that found it; results 294 parts 8.3 to 8.5 hold the probe). Results: `docs/results/298-the-makefile-test-reads-its-own-environment.md`. Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-29 13:04Z, from gx10-1's RED on gates294b. Third person.

## Why

`tests/test_four_gates.py::test_THE_MAKEFILE_IS_WHAT_DROPS_THE_SECOND_INVOCATION_and_only_the_second` (arrived with 283) asserts the Makefile's `REPLAY_GATE ?= 1` default by running a nested `make test`. GNU make exports a command-line override into the recipe's environment, so under `tools/four_gates.sh`'s LIGHT branch (`make test REPLAY_GATE=0`) pytest inherits `REPLAY_GATE=0` and the nested `?=` keeps 0: the "default" call sees the LIGHT shape and the assertion fails. It passed in 283's own receipt only because that receipt was FULL. Every LIGHT receipt on BOTH boxes is red until this lands (gx10-1 gates294b, 1 failed of 10,802; gx10-2 reports the same arm).

## Steps

1. Pre-fix, seen to fail: run that one test with `REPLAY_GATE=0` in the environment (the receipt's shape) and quote the failing assertion; run it with the name unset and quote the pass. Both lines in results.
2. The fix is in the test, not the Makefile: the nested make runs with an environment from which `REPLAY_GATE` is REMOVED for the default call (`env` built from `os.environ` minus the name), so the test asserts the Makefile's default rather than its caller's override. The LIGHT call keeps passing `REPLAY_GATE=0` explicitly. A one-line comment at the site names this brief and the make export rule.
3. Post-fix: the same two runs from step 1 both pass. The Makefile is untouched (`git diff --stat` names one file).
4. Receipt on the union with 294's code (c2189fef) in the worktree; a LIGHT receipt here is itself the proof that the fix holds under the exported override, so the step line says so. Push 298 and 294 together; one DONE.

Constraints: worktree, never the live tree; `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1` set; `-m "not live"`; nothing deleted; no restart in this brief (294 and 289/295 publish at the batch restart already queued).
