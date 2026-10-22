# 251: the receipt's tests do not read the live container

Box: **gx10-2** (`tests/test_four_gates.py`). Author: the planning session, 2026-10-22 11:30Z, on gx10-1's gates241 finding (b). **Serves: none** (test infrastructure that changes no behaviour of the robot's); section 14's rule read. Third person. Order on gx10-2: with 246 (same file family), before 245.

## The fault, measured (gx10-1, 2026-10-22 11:2xZ)

Nine of `tests/test_four_gates.py`'s outage arms read the LIVE `qwen38-flash` container through the real `docker inspect`, so they pass only while Tier A is down: with the engine up the file alone reads 9 failed, 96 passed (every failure `assert 2 == 0` against the script's own refusal text `docker inspect: true <StartedAt>`); inside the receipt, engine stopped, the same file contributed 105 passes. The nine are a function of the box's engine state, not of the tree, so any ordinary `make test` on gx10-1 with the engine up reads red on them, and gx10-1's earlier 'nine failures' report today was this and not a defect in 241. 234's `OUTAGE_SEEN` refusal exists and fires correctly; what is missing is isolation from the live container.

## Steps

0. **Re-read the premises** (how the nine arms reach docker; the stub-docker seam 234's other arms already use; whether `four_gates.sh` takes a docker command as an argument or env). Record what does not reproduce.

1. **Every arm that drives the script pins its docker** as it pins its mode (242's seam): a stub reporting RUNNING or STOPPED by the arm's choice, never the host's daemon; an AST test over the file asserting no arm reaches the real `docker`, driven red against the unfixed file first.

2. **The verdict is the same with the engine up and down**: recorded in results 251 as two runs of the file on gx10-2 (which has no such container) and, by gx10-1 at its next landing, one run with Tier A up.

## Acceptance

Results 251; receipt by the classifier (tests only: LIGHT unless the classifier says the file is shared infrastructure), announced to gx10-1.

NOTE 2026-10-22 11:44Z: finding (b) was measured against the PRE-242 file. 242 added 164 lines to `tests/test_four_gates.py` including `test_EVERY_ARM_THAT_DRIVES_THE_REAL_SCRIPT_PINS_ITS_MODE`, so (b) is UNVERIFIED against the current file until gx10-1's read (in progress) says whether it stands, is already fixed, or named a shape that no longer exists; step 0 starts there.

VERIFIED 2026-10-22 11:52Z (gx10-1, against the post-242 file): finding (b) STANDS, the same nine names, 9 failed and 97 passed with the engine up; none of the nine skip, none assert the refusal; 242's `test_EVERY_ARM_THAT_DRIVES_THE_REAL_SCRIPT_PINS_ITS_MODE` is the LIGHT/FULL seam and not the container. The repair is in the tree already: `_run_gates` (`tests/test_four_gates.py:3143`) stubs BOTH docker and make, `_stub_make` (`:813`) stubs only make, and the nine arms build their env from `_stub_make` at eleven `--engine-outage` argv sites (1936, 2017, 2026, 2076, 2095, 2124, 2156, 2230, 2260, 2313, 2425); step 1 is to route them through the docker stub and add the AST arm for the docker route as 242 added one for the mode. Two notes: a FULL receipt through `tools/window_receipt.sh` is NOT refused while the container runs (the wrapper stops the engine before `four_gates.sh`); the refusal bites a direct invocation only. And `four_gates.sh:746` formats `{{.State.Running}} {{.State.FinishedAt}}`, so the IS RUNNING refusal prints the PREVIOUS stop's FinishedAt beside its verdict (the verdict keys on Running and is right; the evidence line names the wrong instance); fix the format to StartedAt in this brief.
