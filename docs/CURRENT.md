# CURRENT: the live state, the queues, the open items

Rewritten by the planning session at every change; never appended. History is
`docs/HANDOFF-PLANNING-SESSION.md`; the rules are `CLAUDE.md`; the architecture
is `docs/architecture/personality.md`. A worker starts here, reads its brief,
and opens the handoff only for the history of a specific item. Every line below
carries the date it was last true; a stamp older than the newest handoff entry
means this file is behind and the handoff wins.

## The robot (2026-10-22 18:2xZ)

- Live tree on gx10-1: `dfce33ae` (brain and perception, the gated restart of
  about 18:0xZ carrying 228 step 1, 244, 251 and 243; the brain now waits for
  Tier A before it serves). The box power-cycled 08:15Z to 08:16Z
  (clean) and published nothing unreceipted. Tier A serving (`qwen38-flash`, 0.700). The Pi on, body
  0.8.10, camera ok. Ryan recognised.
- Live knobs that matter: `BRAIN_GATE_REST=enforce` (presence and floor in
  shadow); `BRAIN_SOCIAL_MOMENT=1`; `BRAIN_GAZE_POLICY` per 149; the decision
  engine on the Tier B key.
- THE DECISION ENGINE HAS BEEN INERT: no question has ever reached 0.9 and
  `worth` never cleared 0.8 in 598 decisions; `addressed` has never been asked
  (0 rows). Nothing the robot did in nine days came from it. Brief 255.
- 228's addressing state has no producer but the voice path: once OPEN it
  closes on a dismissal phrase or a restart only (a 2 h 45 m mute held OPEN
  through). Step 1b, gx10-2.
- THE `tool_call` ROW HAS NEVER BEEN WRITTEN on the live robot (0 all-time;
  `writer=` missing, the error swallowed): fixed on origin (ee33fd7d), blind
  until gx10-1 publishes it.
- The music search reports 'library' for 'nothing matched' and for two poll
  timeouts alike (his report 22:5xZ; zones read a cache and cannot time out).
  256 step 3b and 3c, gx10-2.
- Known live faults: the face feed can go empty for minutes with the camera
  healthy (241's instruments live; step 5's read with Ryan present owed); the
  head could follow the wrong key for one man (242 live and measured gone in
  shape, 0 wrong-key pose rows since the publish; the focus map's size has no
  row yet); a brain that boots against a dead engine serves an unaligned prefix
  until restarted (252); the brain serves before Tier A is up after a
  boot (243); the console's knobs table misreported the gate modes (244, on origin).

## Receipts and holds (2026-10-22 23:4xZ)

- gates256 on gx10-2 (256 steps 3b/3c), armed 23:39:27Z, due 00:39:27Z;
  every push held to its done or 00:54Z. gx10-1's 7c9171aa landed 16 s inside
  it (self-reported); gx10-2 re-receipts on the union. No FULL window is
  queued on gx10-1 (nothing on its queue classifies FULL).
  The mode is the classifier's: neither a brief nor a pre-arming announcement
  names one (ruled 22:1xZ, 22:3xZ).
- 253 on origin 9e6d8c91, its results 806 lines at origin; gx10-1 reports it
  published. 228, 244,
  251 and 243 are live in tree `dfce33ae`; whether 253 is in the live brain
  is read from gx10-1's restart step line, not yet in results 253. The FULL ceiling is 7200 s. The planning
  session reads origin's `refs/push-take/*` before every push.
- The hold protocol: a receipt is announced to BOTH other sessions per run with
  its tree, due time and the BOX's served resources; the ANNOUNCEMENT IS THE
  ONLY LIVE CARRIER. The window take ref on origin is brief 240's and UNBUILT
  (corrected 23:5xZ: `push_gate.sh` takes a ref around its own push only, TTL
  900 s; a zero under `refs/push-take/*` is absent, not none). The other box
  holds EVERY push (docs included) until done or due plus 15 minutes; a code
  push asks the other box first. The planning session's pushes are held by
  its own hand under the same rule.

## Queues (2026-10-22 23:4xZ)

gx10-1 (the brain's box; publishes; runs the store reads):
1. 255 step 2 DONE (7c9171aa; one floor of four: dismissal 0.47, the other
   three flat). The publish of ee33fd7d waits for gates256's verdict (a brain
   restart re-dials gx10-2's services, which that window owns; one restart
   then carries 1b, 3a and 3b/3c). Then the 228 step 6 re-read; then
   `--hold-from`'s OWNS field (251's amendment). The dismissal count is the
   first week's read, not a pre-ship gate (there are no live dismissal rows
   yet).
3. 228 step 6's re-read after step 1b is live (results 228's 6.7 part).
4. The publishes as they land: 228 step 1b and 256 step 3a (ee33fd7d, on
   origin), then 256 step 3b/3c, 254, 257.
5. 243's live arm, OWED-UNTIL-CONDITION (Tier A down on this box for any
   reason, the next reboot included; ruled 22:4xZ).
6. The owed reads: a stranger's losing vote and a bank below `K_PROTOTYPES`
   for 237; 230 step 5; 226/227's joint day for Ryan's word on the stare;
   233's first ANNOUNCE observation; 224 unmeasured until a stranger stands
   in front of the robot; 248's first live run when it lands.

gx10-2 (builds brain, mind, social, perception and tools code; no store, no
decision service):
1. 228 step 1b and 256 step 3a DONE (ee33fd7d; gates228b LIGHT; publish
   gx10-1's).
2. NOW 256 steps 3b and 3c (the search's three reason slugs, `roon_play`'s
   timeout, the two `\w` docstrings).
3. 240 (the receipt's take ref on origin; two races tonight), then 255 step 3
   (three questions not usable by design; the dismissal floor from the set,
   margin up, after gx10-1's live count) and steps 4 and 5.
4. 254 (the robot can search its own memory on purpose; Ryan's ask).
5. 257 (SOUL.md readable and editable from the console; Ryan's ask 23:0xZ).
6. 252 (a boot probe that fails retries instead of latching), 250 (a job that
   loses its output does not record success).
7. 247 (`make precheck`), 246 (the receipt checks its shared infrastructure
   against origin), 245 (the job grid closes a span at its completion row).
8. 248 (`tools/census.py`), 249 (the nightly retry's constants and two frozen
   legs), then 199, results 205's open section, 239.
Landed this day, awaiting nothing: 228 step 1 (d7cd75a9), 244 (9a119fab),
253 (9e6d8c91), 255 step 1 (468c6fd3).

## Open on Ryan (2026-10-22 22:5xZ)

No decision is open (99 answered 22:5xZ: "sure, err toward talking is fine").
Waiting on his time: the coherence read at 194 stage 4 (no hurry); a read of
4.1; his word on the stare after 226 and 227's joint day; the cone's table
after its day of yaw-ratio data; the mute after 228's first week. His first
ask for music was made and FAILED (brief 256). Details and his answers: `docs/RYAN-DECISIONS.md`.

## The sessions' addresses (2026-10-22 17:0xZ)

A session's LISTED NAME IS PER VIEWER (three machines, three disjoint name
sets) and its from-name rotates per message, so no name is written here as an
address; the bridge id is the identity and the only address with evidence
behind it. gx10-1 is `bridge:session_01PMYJxsQ2drCKYRjkU1Rofn`; gx10-2 is
`bridge:session_01SEVpwNTsJNyVBhnjDs8WZ4`; the planning session is
`bridge:session_01GtbFi1YAUkEwi5Sfh9GDhA`. A listing row that is offline may be
a DEAD earlier session of a live box, and a send to it reports success and
reaches nobody; a send that reports success is not a send that was read. The
remedy, a take ref on origin for the window, is brief 240's and UNBUILT (as of
23:5xZ): until it lands the announcement is the only carrier and a box that has
not heard one has nothing to check. (The earlier sentence here named the ref as
if it existed; both boxes checked an unwritten ref all evening.)

## Standing orders in one place

Downtime is never a concern and nothing operational waits on his word; the
600 s courtesy is printed, never waited on. He talks to the robot only when
directed to test. Fix the bug, not a workaround. No excessive instrumentation.
Token use is watched: reports once at done in the fixed shape, check-in answers
one line, reads through `tools/census.py` once it lands, rules in `CLAUDE.md`
and incidents in `docs/rules/incidents.md`.
