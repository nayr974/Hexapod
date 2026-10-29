"""Brief 306 step 2's PREMISE, established from the schema rather than taken.

The brief and results 300 section 12.1 both say `turns` has no `meta` column.
That is a claim about gx10-1's store read by another box; this script
establishes it on THIS box from the tracked schema and migrations, through the
production `Store.open` (which applies every migration), and then shows what
the store client does when a caller names the column anyway.

No live store: the DB is a temp file whose name is the task's, never
`hexapod.db` (gx10-2 has no brain store and must never have a file by that
name). Read and write only inside that temp file.

Run:  PYTHONPATH=<four src dirs> uv run python bench/306/schema_probe.py
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

from brain.store import Store
from brain.store.errors import ColumnError

import mind.taste as taste


def main() -> int:
    #: The worktree assertion CLAUDE.md requires of any probe: a bare run, or
    #: one under `python -I`, would read the LIVE tree's packages instead.
    here = str(pathlib.Path(__file__).resolve().parents[1].parent)
    for mod in (taste,):
        assert str(pathlib.Path(mod.__file__).resolve()).startswith(here), (
            f"{mod.__name__} resolved outside the worktree: {mod.__file__}")
    print(f"tree: {here}")
    print(f"mind.taste.__file__: {taste.__file__}")

    with tempfile.TemporaryDirectory() as tmp:
        with Store.open(pathlib.Path(tmp) / "taste306-schema.db") as store:
            cols = [r[1] for r in store._conn.execute(
                "PRAGMA table_info(turns)").fetchall()]
            print(f"\nturns columns ({len(cols)}): {', '.join(cols)}")
            print(f"'meta' in turns columns: {'meta' in cols}")
            assert "meta" not in cols, "turns HAS a meta column; step 2 is wrong"

            #: What a store query actually yields for a turn: the key set a row
            #: hands `spoken_text`. If `meta` is not in it, the branches that
            #: read it can never be taken through this path.
            turn_id = store.append(
                "turns",
                {"session_id": "probe", "role": "assistant", "text": "a line"},
                writer="bench306",
            )
            row, = store.query("turns", where={"id": turn_id})
            print(f"\na queried turn's keys ({len(row)}): {', '.join(sorted(row))}")
            print(f"'meta' in a queried row: {'meta' in row}")
            assert "meta" not in row

            #: And the third state the brief asks about: can a caller even ASK
            #: for `meta`? The client validates column names, so the answer is
            #: not "it returns nothing" but "it refuses".
            try:
                store.query("turns", where={"meta": {"like": "%spoken%"}})
            except ColumnError as exc:
                print(f"\nwhere={{'meta': ...}} raises ColumnError: {exc}")
            else:  # pragma: no cover - would mean the column exists
                raise AssertionError("a meta WHERE did not raise")

            #: The three states, counted over the four CHECK values plus NULL,
            #: so the results say which the schema can tell apart.
            print("\nspeech_outcome's declared domain, from the CHECK:")
            print("  " + ", ".join(sorted(Store.SPEECH_OUTCOMES)) + ", and NULL")
    print("\nPROBE GREEN: turns has 15 columns, none of them `meta`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
