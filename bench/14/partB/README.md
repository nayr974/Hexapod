# bench/14/partB: sizing the Self block

Task 14 Part B. `docs/results/14-mind-slice-1.md` "Part B" is the write-up;
these are the files it cites.

| file | what |
|---|---|
| `00-versions.txt` | box, kernel, Tier A (vLLM 0.28.0, `unsloth/Qwen3.8-27B-NVFP4`), Python, uv, at the time of the run |
| `fixture.py` | the `state` rows the block is sized against, each in the shape its writer writes and derived by that engine's own functions (`mind.mood.mood_line`, `mind.soma.beat_text`, `mind.taste.refresh_lines`) |
| `measure.py` | the measurement: `render_self` over the fixture, counted through Tier A's read-only `/tokenize` with the chat template's constant calibrated out |
| `01-sizes.json` | every number, plus the text each was counted from |
| `02-measure.txt` | the same as a table, and the whole block |
| `03-run-time.txt` | `time` of one run |
| `04-tests.txt` | the test and lint runs |

Re-run: `uv run python bench/14/partB/measure.py`. It reads no store, writes
no row, and calls no model -- `/tokenize` is a pure function of the text, and
Tier A must be up for it.
