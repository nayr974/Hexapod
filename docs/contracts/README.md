# Contracts

The six seams from `REWRITE-PLAN.md` section 5, frozen before code. Each is
a document engineers can implement both sides of, with conformance tests
named under `tests/contract/`. Two are carried from RRRobot and extracted
from its source with line citations; four are new designs from the plan and
the measured results in `docs/results/`.

| contract | plan section | origin | files |
|---|---|---|---|
| Body protocol v1 (brain to Reachy CM4) | 5.1 | extracted from RRRobot `brain/reachyd/web`, `turn/`, `robot/src` | `body-protocol-v1.md`, `body-protocol-v1.schema.json` |
| Body protocol v2 (brain to the thin body app) | 5.1 | v1 plus plan 5.1, 6.6 and the gaze proposal; frozen task 37 Part A | `body-protocol-v2.md`, `body-protocol-v2.schema.json` |
| Voice protocol v1 (body to brain gateway) | 5.2 | extracted from RRRobot `cortex/app`, `robot/src` | `voice-protocol-v1.md`, `voice-protocol-v1.schema.json` |
| Base protocol v1 (GX10 to Teensy) | 5.3 | designed; `DESIGN-SUMMARY.md` 7.1 | `base-protocol-v1.md` |
| Model gateway | 5.4 | designed; tasks 01 to 03 | `model-gateway.md` |
| Store | 5.5 | designed | `store.md` |
| Console API | 5.6 | designed | `console-api.md` |

Body protocol v2 was frozen on 2026-09-14 (task 37 Part A) and is what
Phase 5's body app is built against. **v1 is not retired**: the deployed Pi
app speaks it and is the way back from every Phase 5 slice, so both documents
and both schemas are live, with a conformance test each
(`tests/contract/test_body_protocol_v1.py`,
`tests/contract/test_body_protocol_v2.py`). v2's section 8 lists the four v1
frames it drops from the robot socket and the evidence for each; its section 6
answers v1's twelve ambiguities one by one.

`proposals/gaze-frame-v2.md` is now frozen into v2 sections 3.5 and 4.10 and
is kept as the record of how it was arrived at.

Changing a contract is a commit that touches the document, its schema if
any, and the conformance test in the same change. The behaviour rules the
contracts assume are in `docs/rules/`.
