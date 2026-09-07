# Task 18 Part C: the nine jobs as registered

Produced 2026-09-07 on gx10-1 by `bench/18/partC/job-table.py`, which reads
`brain.mind_loop.reflective.JOB_SPECS`, `ARMED`, `PHASES` and each engine
module's own constants. Nothing here is typed by hand.


| job | cadence | refractory | phase | cap | knob | default | tier/pri | quiet | ambient |
|---|---|---|---|---|---|---|---|---|---|
| `mind_predict` | 300 s | -- | -- | -- | `BRAIN_MIND_PREDICT` | on | b/1 | yes | yes (mark_ambient) |
| `mind_loom` | armed (self re-arming) | 900 s | 0 s | 4 live arms | `BRAIN_MIND_LOOM` | on | b/1 | yes | at the tier call |
| `mind_reverie` | armed (self re-arming) | 1500 s | 300 s | 3 live arms | `BRAIN_MIND_REVERIE` | on | b/1 | yes | at the tier call |
| `mind_replay` | armed (self re-arming) | 600 s | 150 s | -- | `BRAIN_MIND_REPLAY` | off | b/1 | yes | at the tier call |
| `mind_preoccupation` | armed (self re-arming) | 1800 s | 450 s | 2 alive concerns | `BRAIN_MIND_PREOCCUPATION` | on | b/1 | yes | at the tier call |
| `mind_belief` | armed (self re-arming) | 900 s | 600 s | -- | `BRAIN_MIND_BELIEF` | off | -- | yes | n/a, no tier call |
| `mind_curiosity_decay` | 300 s | -- | -- | 8 durable / 10 reflective / 10 ephemeral | `BRAIN_MIND_CURIOSITY_DECAY` | on | -- | yes | n/a, no tier call |
| `mind_rest_beats` | 10 s | -- | -- | -- | `BRAIN_MIND_REST_BEATS` | on | -- | yes | n/a, no tier call |
| `mind_writeback` | 10 s | -- | -- | 24 pending | `BRAIN_MIND_WRITEBACK` | on | -- | yes | n/a, no tier call |

wall caps: mind_predict 38 s, mind_loom 90 s, mind_reverie 90 s, mind_replay 90 s, mind_preoccupation 90 s, mind_belief 30 s, mind_curiosity_decay 30 s, mind_rest_beats 5 s, mind_writeback 10 s
first fire of the armed jobs: {'mind_loom': 0.0, 'mind_reverie': 300.0, 'mind_replay': 150.0, 'mind_preoccupation': 450.0, 'mind_belief': 600.0}
