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

## The fix (2026-09-23, Part C.3) and what it cost the instruments

The lookahead shipped and did nothing: `_produce_queue` awaited the whole of
clause N's `_produce` before taking N+1 (`session.py:2376` at `cb8d436b`), so
two engine calls never overlapped, `_ahead` never passed 1 and the gate never
bound. The fix is in `brain/src/brain/gateway_voice/session.py` (uncommitted
at the time of writing; **no brain restart was taken -- a restart is a publish
and Ryan takes it**).

| file | what it is |
| --- | --- |
| `gap-demo-before-fix.txt` | `gap_demo.py`, in its new four-arm form, run against a `git archive HEAD` copy on tmpfs. The live-rate arm reproduces the live failure: 589.5 ms per boundary and `held_b` 0 at every take. |
| `gap-demo-after-fix.txt` | The same file against the fixed tree: 13.1 ms, `held_bytes_max` 95040, and the takes finally read `room`. |
| `fix-tests-seen-to-fail-at-HEAD.txt` | The two tests the fix adds, run against the same HEAD copy. Both fail on behaviour and not on a missing attribute. |
| `task67-offline-report-after-fix.json` | Task 67's harness re-run offline on the fixed tree, all twelve arms and all four cancel controls, `held` included: `OFFLINE_QUALIFIED`, every control `pass`, `post_cancel_input_bytes` 0 on each, `orphan_tasks.alive_unawaited` empty. Its `held` phase gained one clause to its precondition -- see below. |
| `take_probe.py` | Prints the take record of each clause for the sequence test's own three clauses at the live rates, so the two assertions its first one stops short of can be read at HEAD. |

`gap_demo.py` gained the setting that was doing all the work and was never
written down. It had modelled the engine's time to first byte and nothing
else, so its engine produced a whole clause the instant it was asked -- an
engine of infinite speed, against which the hold saturates at any finite sink
and the producer is always blocked inside the stream. The robot's engine makes
audio at 1/0.67 = 1.4925x real time and the live socket accepts it at about
1.49x (4.56 s handed over in 3.06 s, nine clauses), **the same rate**, so
live the hold never filled at all. Both are `--engine-rate` and `--sink-rate`
now and the default arm is the live pair; the 1.0x sink is kept as the second
arm, which is where the old 20.4 ms came from.

`gap-demo-output.txt` above is the record of the run the prose in the section
before this one quotes, on the two-arm form of the file. It is not re-runnable
against the current `gap_demo.py`, which prints four arms.

The `held` phase of `bench/67/gx10-2/package.py` had to gain `sink.raw_bytes>0`
to its wait. It asks for "clause N+1 waiting behind clause N's FRAMES" and then
requires the `audio.cancelled` frame, which contract 4.3 sends only if the
clause had already sent `audio.start`; "frames are going out" was never in the
wait because the other three clauses implied it -- the hold could only fill
with a producer blocked inside it, which took long enough that the sender had
certainly started. With the fix the `start` record is queued at the TAKE, so
the sender is inside clause 0 before clause 0 has a chunk while clause 1's lane
fills. Measured at the break on the fixed tree: `sending True, clause_index 0,
held 4800, speaking False, raw_bytes 0` -- and the cancel was then correctly
silent against a phase that expects the frame. The phase failed
`cancelled_frame_seen False, expected True` until the clause was added.
