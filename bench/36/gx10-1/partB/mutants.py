"""Task 36 Part B: the two mutants the yield must be seen to fail against.

CLAUDE.md: "A check is seen to fail before it is trusted ... a new assertion is
run once against input that must fail it, and the failure is in the results
beside the pass."

A yield has two ways to be wrong and they are not symmetric:

  * `never`  -- the probe always answers "quiet", so the gist behaves exactly
                as it did before Part B and A.3.6's collapse is unfixed. This
                is the mutant a test that only checks "the gist still runs"
                would pass.
  * `always` -- the probe always answers "speaking", so the gist never runs
                again and `state.room_now` loses its fold after 180 s. **This
                is the likelier bug of the two** -- an over-broad "is anything
                happening" query is how a yield is usually got wrong, and it is
                the one the append-only `runs` table hands you for free
                (see `SpeechProbe`'s docstring). A test suite that only pinned
                the yields would pass it.

Run as a pytest plugin:

    uv run --no-sync python -m pytest tests/rules/test_perception_gist_yield.py \
        -p bench.36.gx10-1.partB.mutants --mutant=always

is not importable (the path has dots and a dash), so `seen_to_fail.sh` sets
`PYTHONPATH` to this directory and uses `-p mutants` instead.
"""

from __future__ import annotations

import os

from perception import gist as gist_mod

MUTANT = os.environ.get("GIST_MUTANT", "")


def pytest_configure(config):
    if MUTANT == "never":
        def busy(self):
            return False, "", {}
    elif MUTANT == "always":
        def busy(self):
            return True, gist_mod.REASON_STREAMING, {"run_id": "mutant"}
    else:
        raise SystemExit("GIST_MUTANT must be 'never' or 'always'")
    gist_mod.SpeechProbe.busy = busy
    print(f"\n*** MUTANT ACTIVE: SpeechProbe.busy always says "
          f"{'not speaking' if MUTANT == 'never' else 'speaking'} ***")
