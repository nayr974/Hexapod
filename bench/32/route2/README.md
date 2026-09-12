# Task 32 route 2: the measurements behind `brain/turn/enrolment_wake.py`

Box gx10-1, 2026-09-12, Tier A `qwen3.8-flash-next` at `http://127.0.0.1:18300`,
vLLM `0.1.dev20073+g8e685d198-81fad4b8`, `max_model_len 131072`, serving the
live brain (PID 2589596) at the same time. Every number here was taken with the
brain up; none of them is a quiet-box number.

| file | what it is | command |
|---|---|---|
| `00-thinking-off.txt` | the literal thinking-off probe: request body and response, then the same request with thinking on | `uv run --with httpx python bench/32/route2/probe_thinking_off.py "Ryan." off 512` and `... on 700` |
| `01-accuracy.txt` | the extraction's accuracy, wall time and token cost, 7 utterances x 8 repeats, thinking off, temperature 0.7 | `uv run --with httpx python bench/32/route2/measure_extract.py 8 512` |
| `02-token-ceiling.txt` | the `max_tokens` sweep that sets `enrolment_wake.MAX_TOKENS` | `uv run --with httpx python bench/32/route2/ceiling.py` |
| `../gate/route2-n21/` | the four-fixture gate, 21 repeats each, end to end through `RunEngine` | `HEXAPOD_REPLAY_REPEATS=21 HEXAPOD_LIVE_OUT_DIR=bench/32/gate/route2-n21 uv run pytest tests/rules/test_enrolment_wake_replay.py -p no:randomly -q --live -s` |
| `../gate/route2-4604-control/` | fixture A with and without `turns` row 4604's false claim, 8 repeats per arm | `HEXAPOD_4604_REPEATS=8 HEXAPOD_LIVE_OUT_DIR=bench/32/gate/route2-4604-control uv run pytest tests/rules/test_enrolment_wake_replay.py -p no:randomly -q --live -s -k test_e_row_4604` |

The two probe scripts hold the schema and system prompt as a copy of
`brain/turn/enrolment_wake.py`'s, deliberately: they are what was measured
BEFORE the module existed, and a probe that imports the thing it is measuring
cannot be re-run to check the module against its own evidence.
