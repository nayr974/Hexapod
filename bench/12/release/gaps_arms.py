#!/usr/bin/env python3
"""bench/12/ttft/gaps.py, run over THIS pass's two release arms.

    uv run python bench/12/release/gaps_arms.py [poll] [event]

`bench/12/ttft/common.py` hard-codes `ROOT` to the task 11 addendum's arms and
`ARMS` to that pass's two names, because it was written to read committed
files. Nothing else about it is arm-specific -- the same `ledger-audit.txt`,
`pacing-rows.md`, `run_ids.txt`, `pi-journal.txt` and `chain.txt` are written
here by the same scripts -- so this points those two module constants at
`bench/12/release/runs/` and calls `gaps.main()` unedited. Neither file under
`bench/12/ttft/` is modified.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ttft"))

import common  # noqa: E402
import gaps  # noqa: E402

common.ROOT = HERE / "runs"
common.ARMS = tuple(sys.argv[1:]) or ("poll", "event")
gaps.common.ROOT = common.ROOT
gaps.common.ARMS = common.ARMS
gaps.main()
