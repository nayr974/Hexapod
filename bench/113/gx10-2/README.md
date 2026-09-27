# task 113 A.2 — the synthetic sequences: the run's record

`sweeps.log` and `phantom.log` are the tables the sweeps produced, and the
receipt of the runs that produced them. They stay here.

**The harness itself moved** (task 112 C.14). It is
`tests/rules/churn_sequences.py`, imported normally by
`tests/rules/test_person_churn_sequences.py`.

It was here, and the test loaded it by path — which made a `bench/` file a **live
dependency of the suite**. That is the wrong shape in both directions: `bench/`
is the frozen record of a run and is excluded from ruff for that reason, so the
harness was unlinted *and* load-bearing. Task 112 C.13 is where it bit — adding
one field to `gallery.Match` broke the hand-written stub inside this harness and
with it four tests, so the repair had to edit a file whose whole premise is that
it does not change.

Re-run the sweeps from the new location:

    .venv/bin/python -m tests.rules.churn_sequences --sweep occlusion

The numbers those logs hold are in `docs/results/113-person-churn-reidentification.md`.
