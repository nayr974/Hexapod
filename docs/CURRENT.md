# CURRENT: the live state, the queues, the open items

Rewritten by the planning session at every change; never appended. History is
`docs/HANDOFF-PLANNING-SESSION.md`; the rules are `CLAUDE.md`; the architecture
is `docs/architecture/personality.md`. A worker starts here, reads its brief,
and opens the handoff only for the history of a specific item. Every line below
carries the date it was last true; a stamp older than the newest handoff entry
means this file is behind and the handoff wins.

## The robot (2026-10-22 14:0xZ)

- Live tree on gx10-1: `450228fb` (brain and perception, the gated restart of
  13:54:05Z carrying 241 and 242). The box power-cycled 08:15Z to 08:16Z
  (clean) and published nothing unreceipted. Tier A serving (`qwen38-flash`, 0.700). The Pi on, body
  0.8.10, camera ok. Ryan recognised.
- Live knobs that matter: `BRAIN_GATE_REST=enforce` (presence and floor in
  shadow); `BRAIN_SOCIAL_MOMENT=1`; `BRAIN_GAZE_POLICY` per 149; the decision
  engine on the Tier B key.
- Known live faults: the face feed can go empty for minutes with the camera
  healthy (241's instruments live; step 5's read with Ryan present owed); the
  head could follow the wrong key for one man (242 live; its publish read
  owed); a brain that boots against a dead engine serves an unaligned prefix
  until restarted (252); the brain serves before Tier A is up after a
  boot (243); the console's knobs table misreports the gate modes (244).

## Receipts and holds (2026-10-22 15:2xZ)

- None announced at 15:2xZ; gx10-1's 251 FULL receipt (Tier A down about 80
  minutes) is coming and will be announced before the stop. The planning
  session reads origin's `refs/push-take/*` before every push.
- The hold protocol: a receipt is announced to the OTHER box per run with its
  tree and due time; the other box holds EVERY push (docs included) until done
  or due plus 15 minutes; a code push asks the other box first. The planning
  session's pushes are held by its own hand under the same rule.

## Queues (2026-10-22 15:2xZ)

gx10-1 (the brain's box; publishes; runs the store reads):
1. 251 (reassigned 14:5xZ: the nine receipt arms that read the live container
   red every LIGHT receipt on this box), then 243 (built at b67ac27e, awaiting
   its receipt on top of 251).
3. The owed reads: 242's publish read; a stranger's losing vote and a bank
   below `K_PROTOTYPES` for 237; 230 step 5; 226/227's joint day for Ryan's
   word on the stare; 233's first ANNOUNCE observation; 224 unmeasured until a
   stranger stands in front of the robot.
4. 248's first live run when it lands.

gx10-2 (builds brain, mind, social, perception and tools code):
1. 228 step 1 LANDED (d7cd75a9; steps 2 to 4 unbuilt; publish gx10-1's after
   251 and 243). Then 244 (next (the addressing state machine; the census is at cf31e52a; the brief's
   tail carries the corrections; opener 4 ON; it lands measured or not at all).
3. 244 (the console reads the live gate modes, not the knobs mirror), then
   252 (a boot probe that fails retries instead of latching), then 250 (a job
   that loses its output does not record success).
4. 247 (`make precheck` before any receipt is armed), then 246 (the receipt
   checks its shared infrastructure against origin), then 245 (the job grid
   closes a span at its completion row). 251 moved to gx10-1.
5. 248 (`tools/census.py`), 249 (the nightly retry's constants and two frozen legs), then 199, results 205's open section, 239, 240.

## Open on Ryan (2026-10-22 12:2xZ)

Decision 98 (which phrases silence the robot for 15 minutes; 228 builds on the live seven meanwhile); the coherence read at 194 stage 4 (no hurry); a read of 4.1; his first ask for
music (221 and 222's live read); his word on the stare after 226 and 227's
joint day; the cone's table after its day of yaw-ratio data; the mute after
228's first week. Details and his answers: `docs/RYAN-DECISIONS.md`.

## Standing orders in one place

Downtime is never a concern and nothing operational waits on his word; the
600 s courtesy is printed, never waited on. He talks to the robot only when
directed to test. Fix the bug, not a workaround. No excessive instrumentation.
Token use is watched: reports once at done in the fixed shape, check-in answers
one line, reads through `tools/census.py` once it lands, rules in `CLAUDE.md`
and incidents in `docs/rules/incidents.md`.
