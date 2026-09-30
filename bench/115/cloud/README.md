# bench/115/cloud

`nod_sim.py` drives the real `body.motion.manager.MovementManager` (fake
sink, 47 Hz, 240 s) with a rest frame at a given depth, and prints:

- the doze nod's catch gaps;
- the ticks the touch gate would see over `MAX_CMD_SPEED`;
- the commanded head pitch speed after the gate reopens.

    uv run --no-sync python bench/115/cloud/nod_sim.py 0.93

Run on 2026-09-29 at `6b2e895`, Python 3.12.3. Results are in
docs/results/115-phantom-tap-source.md.

Searches for a fixed 20 s timer in the body package, run from the repo root:

    grep -rnE "^\s*[A-Z_]*(_S|_SEC|_SECONDS|_PERIOD|_INTERVAL)[A-Z_]*\s*[:=].*" body/src/body --include=*.py
    grep -rnE "(sleep|wait|timeout|period|interval|every)[^#]*\b(20|20\.0|10|10\.0|40|40\.0|5|5\.0)\b" body/src/body --include=*.py
    grep -rn "IdleRefresh\|REFRESH_PERIOD_S\|IDLE_REFRESH" body/src --include=*.py
