# Task 71 Part A raw, gx10-1

Written 2026-09-23 by the gx10-1 worker session. Part A only: the build and
the tests. **No brain restart was taken** -- a restart is a publish and Ryan
takes it at the three-clause gate (Part B.1).

| file | what it is |
| --- | --- |
| `sequence-tests-against-serial-HEAD.txt` | `tests/rules/test_clause_lookahead.py` run against a `git archive HEAD` copy of the tree on tmpfs, i.e. the SERIAL pipeline. Six of the six sequence tests fail; the switch-back control passes. This is CLAUDE.md's "a check is seen to fail before it is trusted". |
| `task67-phase4-offline-report.json` | Task 67's harness with its fourth phase (`cancel_held`), offline, all twelve arms plus four cancel controls. `synthetic_instrument_controls.cancel_held`. |
| `held_probe.py` | Runs task 67's fourth phase alone, beside `package.py` so `ROOT=parents[3]` resolves (task 67's progress notes record a run from `/dev/shm` that died on exactly that). |
| `mutant_a.py` `mutant_b.py` `mutant_c.py` | The negative controls. Each mutates a tmpfs copy of the tree and is run against phase four and the sequence tests. A is the drain dropped, B the per-record and per-frame epoch, C every epoch check at once. |

## How each was run

    # the serial arm
    D=/dev/shm/task71-serial
    git archive HEAD | tar -x -C "$D"
    cp tests/rules/test_clause_lookahead.py "$D/tests/rules/"
    cd "$D" && PYTHONPATH="$D/brain/src:$D/body/src:$D/mind/src:$D/perception/src" \
      .venv-of-the-real-tree/bin/python -m pytest tests/rules/test_clause_lookahead.py -p no:randomly --tb=short -q

`PYTHONPATH` is what makes the arm honest: the venv's editable installs are
plain `.pth` files appended during site processing, so a `PYTHONPATH` entry
shadows them. It was verified by importing and printing `__file__` before any
test was run, rather than assumed.

    # task 67, offline, fourth phase included
    cd bench/67/gx10-2
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
    BRAIN_SPEECH_ONSET_PATH=/dev/shm/task71-67/onset.json \
    PERCEPTION_SEV_ONSET_PATH=/dev/shm/task71-67/onset.json TASK66_OFFLINE_LIVE=1 \
    ../../../.venv/bin/python live_entry.py --offline \
      --output /dev/shm/task71-67/out/offline-report.json --scratch /dev/shm/task71-67/scratch

No PCM under `bench/`: the captures stayed on tmpfs and the report carries
`capture_sha256` and the tmpfs path, as task 67 did. The tmpfs copies were
removed at the end of the task and gave their pages back.

## The quantity, not only the order

`gap_demo.py` measures invariant 8b's own quantity -- clause N's last byte
handed to the socket to clause N+1's first -- against a socket that takes
20 ms of audio every 20 ms and an engine with a time to first byte. Its output
is `gap-demo-output.txt`, which is the run these numbers are quoted from (the
arms jitter by a few tenths of a millisecond between runs, so the file is the
record and the prose follows it):

    serial    gap_ms_median 575.5   gap_ms_max 575.9   requests 5  boundaries 4
    lookahead gap_ms_median  20.4   gap_ms_max  20.8   requests 5  boundaries 4

The serial arm is the instrument's control and it comes back at **575.5 ms**
against the five nights' measured 574.5 ms median (558.6 to 575.4 by night),
so the file is measuring the quantity invariant 8b names. The lookahead arm
leaves **20.4 ms**, which is one 20 ms frame: the sink simply took the next
frame on its next tick and there was no hole at all.

This is the byte stream and not playback. `t_end_ms` is "handed to the
socket", and whether a hole is heard depends on the Pi's lead, which results
70 modelled running out 8.0 % of the time and did not measure. Part B.2 and
B.4 are the claims about sound.
