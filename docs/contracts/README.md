# Contracts

The six seams from `REWRITE-PLAN.md` section 5, frozen before code. Each is
a document engineers can implement both sides of, with conformance tests
named under `tests/contract/`. Two are carried from RRRobot and extracted
from its source with line citations; four are new designs from the plan and
the measured results in `docs/results/`.

| contract | plan section | origin | files |
|---|---|---|---|
| Body protocol v1 (brain to Reachy CM4) | 5.1 | extracted from RRRobot `brain/reachyd/web`, `turn/`, `robot/src` | `body-protocol-v1.md`, `body-protocol-v1.schema.json` |
| Voice protocol v1 (body to brain gateway) | 5.2 | extracted from RRRobot `cortex/app`, `robot/src` | `voice-protocol-v1.md`, `voice-protocol-v1.schema.json` |
| Base protocol v1 (GX10 to Teensy) | 5.3 | designed; `DESIGN-SUMMARY.md` 7.1 | `base-protocol-v1.md` |
| Model gateway | 5.4 | designed; tasks 01 to 03 | `model-gateway.md` |
| Store | 5.5 | designed | `store.md` |
| Console API | 5.6 | designed | `console-api.md` |

Body protocol v2 (the thin body app) is specified in `REWRITE-PLAN.md` 5.1
and gets its own document when Phase 5 starts; v1 is what Phase 2 runs
against.

Changing a contract is a commit that touches the document, its schema if
any, and the conformance test in the same change. The behaviour rules the
contracts assume are in `docs/rules/`.
