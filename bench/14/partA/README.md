# bench/14/partA — migration 0007 and the Part A test runs

`verify-migration-0007.py` is the verifier, in the shape task 12 used for 0005
(`bench/12/migration0005/verify_0005.py`) and task 13 for 0006
(`bench/13/verify-migration-0006.py`): snapshot a database with the SQLite
backup API over a **read-only** connection, run the migration on the copy with
`executescript`, and compare every fact that must not change against the one
that must.

The live store at `~/.local/share/hexapod/hexapod.db` was never opened for
writing by anything here.

| file | what |
|---|---|
| `00-migration-0007-schema6-snapshot.json` | the widening, 11 → 15 values, on a schema-6 copy of the live store taken at 21:38Z before 0007 was in `brain/` |
| `01-migration-0007-live-snapshot.json` | the same file run again after `brain.service` had applied 0007 (21:41:00.965Z): 15 → 15, idempotent, every fact unchanged |
| `02-tests-partA.txt` | `uv run pytest tests/rules/test_mind_*.py tests/contract/test_store.py -q` |
| `03-lint.txt` | `uv run ruff check .` (the `make lint` target) |

Both JSON reports end with a `VERDICT` line. The verifier accepts a `CHECK`
that starts at eleven (a widening) or at fifteen (a re-run against an
already-migrated store); `check_before` in the report says which.
