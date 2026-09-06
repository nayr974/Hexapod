# tests

The five test kinds of `REWRITE-PLAN.md` section 8, one directory each, as
named in section 4 (`tests/ golden, replay, rules, contract, sim`).

| directory | section 8 kind |
|---|---|
| `rules/` | Rules tests |
| `golden/` | Golden tests |
| `replay/` | Replay harness |
| `contract/` | Contract tests |
| `sim/` | Sim |

Section 8 also names integration tests and soak; those get a home when the
integrations exist, and are not part of the task 07 skeleton.

`conftest.py` holds the shared configuration. It defines `--replay-root`
(default `~/corpora/rrrobot`), the path to the recorded RRRobot corpora that
`replay/` reads and that are deliberately not in git.

At task 07 the only test in the tree is `test_import_smoke.py`, which
asserts that `brain`, `mind`, `perception` and `body` import.

Run everything from the repository root: `uv run pytest`, or `make test`.
