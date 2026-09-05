"""Engine adapters for bench/05/tts_feed.py (task 05, Part B).

The contract is in `base.py` and, in prose, in `README-adapters.md`. Nothing
engine-specific is imported here: `tts_feed.py` resolves an adapter by name
and imports that one module only, at run time, so a missing or broken engine
client breaks exactly one `--engine` and never `--dry-run`.

Module names the harness expects, one per task 05 Part C candidate:

  mock.py         no engine; validates the harness itself
  kokoro.py       the floor: Kokoro, no cloning, no emotion control beyond
                  the voice choice
  fish_omni.py    the baseline: Fish s2-pro on vLLM-Omni, the cloned voice
                  and the inline tags
  <candidate1>.py the first of the two open streaming TTS engines with
  <candidate2>.py voice cloning and emotion or style control, named by
                  `bench/05/scoping.md`. Add the file names and their
                  aliases below when the scoping picks them.

`--engine NAME` maps to `bench/05/adapters/NAME.py`; the alias table lets an
engine be named more naturally on the command line.
"""

ALIASES = {
    "mock": "mock",
    "dry": "mock",
    "kokoro": "kokoro",
    "fish": "fish_omni",
    "fish_omni": "fish_omni",
    "s2pro": "fish_omni",
    "s2-pro": "fish_omni",
    # <candidate1> and <candidate2> add their aliases here.
}

EXPECTED = [
    "mock",
    "kokoro",
    "fish_omni",
    "<candidate1>",
    "<candidate2>",
]
