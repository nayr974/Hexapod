# CURRENT: the live state, the queues, the open items

Rewritten by the planning session at every change; never appended. History is
`docs/HANDOFF-PLANNING-SESSION.md`; the rules are `CLAUDE.md`; the architecture
is `docs/architecture/personality.md`. A worker starts here, reads its brief,
and opens the handoff only for the history of a specific item. Every line below
carries the date it was last true; a stamp older than the newest handoff entry
means this file is behind and the handoff wins.

## RESUMED 2026-10-29 01:17Z (Ryan: "let's continue"; origin unchanged since aa7d970b through the pause). gx10-2 DONE 292 steps 2-3 (code 9ed5e36f, records 9d6db788; gates292a LIGHT, 10,668 passed): one Roon client per core, reused, the old one closed on rebuild; a storm detector with one `roon_socket_storm` row, one rebuild then halt; the leak's site was the scrobbler's `now_playing_source` on its 600 s clock and the runner's family registration on transition, both fixed (results 292's 1.2 part); harness count pre-fix 1-6 clients against 1 flat. PUBLISH: gx10-1's one restart with 288 (before-read taken 01:58:40Z: 116 of 131 sockets to the core's port, 488 threads, 958 MB RSS after 2.80 days, pid resolved by `pgrep -P` from the launcher). gx10-2 DONE 290 step 3 + 293 (code 33c978ec, records 879e101f; gates290b LIGHT, 10,714 passed): one call plays a TRACK (search, descend, `Play Now` in one browse session; `roon_play_music`); an ALBUM refuses `action_missing` carrying the unread page, its action level still unmeasured (290 amended: gx10-1's probe reads one level deeper, then gx10-2 adds the album leg); `library` wore four faults, the fourth `search`'s own results load; an unanswered action is `play_unconfirmed` and latches the zone; the music procedure is in prompts/. PUBLISHED 03:23:03Z (gx10-1, span de317175..b326367e; 23 tools, `roon_play_music` live; prompts/ cost +652 chars of text, 0 on the wire, prefix unchanged). RYAN'S FIRST PLAY: 293 step 5 read (a276fd37): both were right; the one-call tool refused truthfully (the album's action list offered Shuffle and Start Radio, no Play Now), the robot fell back to `roon_play` by key, which fires the first action BY POSITION, so it shuffled and reported success (first ok play row ever, 1 of 13). 293 amended: `play_key` chooses by title; the album leg plays from the recorded pages. Album level: the probe is enabled again, gx10-1 reads it now. 289 DONE (code 6321abb9, records 4cab663c; gates289a LIGHT, 10,732 passed; rows 6.2 and 11 moved): `view.` is an arm prefix; publish is gx10-1's next restart with the per-budget census. Two findings ruled into brief 295: the reflective budget had one spare slot (10 against 4+3+2) and now faces 32 open glances, so glances get their OWN budget sized from the census; and `is_arm` is a string prefix, so a question starting with a faculty word (`loom weaving`) has read as an arm since the prefixes began, so arm-ness becomes a field the writer sets. 295 STEP 1 DONE (code 04fcfcc4, records cd1db4b1; gates295a LIGHT, 10,764 passed): arm-ness is a `kind` field the writer sets; the brief named two writers and there are SIX, two of them building a fresh payload that would have produced silent fallback rows (results 295's 3 and 7.1 parts); publish rides gx10-1's next restart. gx10-2 NOW 293's `play_key`-by-title fix, then 296 step 2 and 297 step 2 as gx10-1's reads land, 293's shuffle fix if the row says so, then 291 step 2 (when results 291 part 1 lands), 293's album leg (when the album page lands), 295 step 2 (after the census); gx10-1 DONE 288 (code 5e1a1b08, records f8a873b1; gates288b LIGHT on the union, 10,680 passed): the brain's engine boot read used docker's time window, which stops at the 2026-10-24 power-cut line, so the boot window read 0 bytes for five days (3,069 unavailable rows, errors 0); it now tails and filters by each line's own stamp, provenance on the verdict. PUBLISH (one restart, 292 and 288 together) ruled past the quiet gate's clause 2 a second time on the same two stale runs, the exception verified 4/4 by gx10-1 (records de317175), and then `systemctl --user restart brain` was REFUSED by gx10-1's permission classifier as a production deploy, not routed around: Ryan approved it in gx10-1's session (gx10-1 relays his words as a standing restart grant; the planning session records the grant as a rule only once he confirms it in his own session) and gx10-1 restarted the brain at 02:46:14Z: live tree de317175, all five modules in force by `.pyc`; THE LEAK IS GONE on the first read (threads 379 to 29, RSS 960 MB to 427 MB, sockets to the core 1 to 0, 0 storm lines in the first 86 s against 1,086 before); VERDICT at +30 min (03:16:34Z): 0 storm lines at +15 and +30 against the old boot's 2 and 60, one socket to the core at both marks; THE LEAK FIX HOLDS. Threads 29 to 49 to 70 over 30 min are UNMEASURED against any steady state: 292 step 4 reads them at +1/+3/+6 h on the next boot (292 amended). Corrections in results 292: the 116-socket figure was a dated peak, not a level; the first lines-per-minute figure used a string compare and is retracted; the live storm signature is 'Socket connection lost' / 'Session unexpectedly disconnected'; brief 294 makes the gate read the serve line the way 288 reads the boot. Socket count is churn (116 then 1, 1, 8, 1 on one pid); the leak's instrument is threads (366 floor) and ~1,500 reconnect lines a minute. 294 BUILT, RED on the replay gate only (code c2189fef, records aac477be, local; clause 2 now bounds on the serve line via `tail:120000`, live SHUT to OPEN, 16872/16874 outside the window): the LIGHT receipt on gx10-1 ran replays with Tier A up and two GPU arms outside the span failed (one SIGSEGV, 20 of 20 NVRM NO_MEMORY lines in the window, the replay arm's own detector). Ruled: 283 step 5 broadened (LIGHT on gx10-1 runs `-m "not replay"`; replays are FULL's), then 294 re-receipts LIGHT. The engine's own state is read from the engine, not the NVRM lines. Ryan's asks 03:58Z go first on gx10-1: 293 step 5 (his play row: shuffle said, play done), 290's album-level probe read, 296 and 297 step 1 DONE (75508828). 296: the `unanswered` close is a fixed 30.0 s window with no knob, anchored so it fired 11.189 s BEFORE the robot's last audible frame; his reply 6.662 s after that frame was gated `addressing:overheard`; 3 of 10 of his replies inside 30 s refused, 4 of 4 such closes have this shape. 297: `UtteranceBuffer` never resets, so Granite's clip is every mic frame since the previous final up to the 60 s cap; 20 of 22 capped clips phantom against 7 of 314 under it; 27 of 336 Granite rows against 0 of 377 Parakeet. Both fixes handed to gx10-2 (step 2 each). Then 283 (FULL by the classifier), 294 re-receipt, 292 step 1 and 4, 283, 249's data half, 248 step 3, 291 step 1, and the publishes. The standing fault below stands until 292 lands.

## PAUSED (Ryan, 2026-10-26 07:22Z: "let's pause after the current in progress work is complete (not the whole queue, just what is running right now)")

Both workers finish the item in hand and launch nothing new: gx10-1 landed 290 steps 1-2 and 2b (4b5b99ea, 4673c33a, 48478e42) and STOPPED (288 not started). The walk (results 290's 2.7 and 2.8 parts): a TRACK's actions sit at level 3 (`Play Now`, `Add Next`, `Queue`, `Start Radio`, all hint `action`) and `play_key` would reach them; an ALBUM is still `list` after two descents, so Ryan's two album keys refused correctly (`not playable here ... hint 'list'`) and would have on a healthy socket too; the album's action level is ABSENT from the record (two-line probe change, 2.10 part). The storm is the brain's own long-lived client: 1,002 cycles over 89 min on child A while the probes saw 0 of 38 on the same core; the restart empties the leak and it refills (child B 83 cycles, 3/min). Roon keeps the probe's approval across processes; `Hexapod probe` stays enabled. gx10-2 landed 247 (code 959d4d1c, records c9565b81; gates247a FULL, five gates 0, 10,633 passed; `make precheck` writes `.precheck/<tree-id>` on green and the two receipt scripts refuse to arm at exit 98 without it; `union_check`'s selector gains a string-constant matcher for the pair that cost gates246 its receipt; CLAUDE.md line added by the planning session) and STOPPED. STANDING FAULT CLEARED 2026-10-29 02:46Z by 292's publish (verdict at +30 min). Was, at the pause: the brain's Roon client leaks one connection per 600 s integration probe, so about twenty minutes after any brain start every Roon call fails (`Connection is not (yet) ready!`); music asks fail until brief 292 lands; a restart buys twenty minutes and is not taken. Everything else is live: Granite second pass (285), 284, 287 (search retry, `roon_browse`), 282, 275's camera ladder. RESUME ORDER: gx10-2 292 steps 2-3 (the leak), then 290 step 3 with 293 (one-call play), 291 step 2, 289; gx10-1 288, 292 step 1, 283, 249's data half, 248 step 3, 291 step 1, and the publishes. On Ryan: the 113 delete; asking the robot to play once 293 is live.

## The robot (2026-10-22 18:2xZ)

- gx10-1 WENT DOWN HARD 2026-10-24 10:00:00Z and came back 18:21:02Z (8 h
  21 m; the journal stops mid-stream, no shutdown entry, no fault line in the
  last ten minutes: Ryan, 2026-10-24: "the power was off"; console login
  18:25:10Z). The brain, engine and perception re-start by their units on the
  same tree; gates272b died mid-suite (LOST MEASUREMENT, not a red), re-armed as
  gates272c on d79232fb at 18:28Z.
- Live tree on gx10-1: `e019089b` (brain-only restart 2026-10-24 09:28:32Z,
  child 1711545; 271 and 260's departure amendment live: a hedge on a quiet
  phrase withdraws, OPEN closes by `unanswered` after 30 s, `absent_for_s` on
  the departure close; `unanswered` 0 of 0 opportunities, no `social.dismissal`
  row yet carries `branch`) over `e1a5aae7` (brain-only restart 2026-10-24
  04:51:00Z, child 1268533; 250 live, `BRAIN_DECIDE_ADDRESSED=1` confirmed by name in the
  child's environ, the `addressed` shadow ask asked 11 by 07:5xZ, cleared 0,
  `not_usable` by design, ruling 61's baseline accruing) over `2b66f0be`
  (brain-only restart 2026-10-24 03:25:11Z, child 1211856; 252 live: `/health.boot_probes` present, outstanding empty,
  the first two `boot_probe` rows ever on both transitions; the engine was up,
  so the deferred-and-recovered path is UNEXERCISED until an engine outage
  spans a brain boot) over `79e74949` (brain-only restart 2026-10-24 02:38:02Z,
  child 1150769; 264's `fired` field live, first write loom 02:40:13Z, belief
  absent, its `last` the seed) over `c3bfebc4` (brain-only restart 2026-10-24 01:53:59Z,
  child 1093109; 262's scan live: reverie 36 items, curiosity 353 scanned) over
  `cb983c48` (brain-only restart 2026-10-24 01:40:18Z, child 1091726, span ea043dae..a027ff84; carries 262's field fix and 240 (c)
  from 7b3b11bb and 265: the engine barrier at 872 probes / 877.2 s,
  `TimeoutStartUSec` 44 min 36 s, `make units-install` applied; no perception
  restart, `mind` is not imported by perception) over `5218e98b` (docs; `wait-engine.sh` in force by path) over `8cf79de9` (brain-only restart 2026-10-23 23:48:17Z,
  child 777947, span 3220c626..ae57c39e, 20 files, code only under the console
  API and page; carries 262 (the console lists every count card's items; live
  read 351 items, all text resolved) and 240 (b); the ordered restart before it
  was 3180c8d4 at 20:49:47Z, perception child 286325 unchanged) carrying 260 (the 30 s reply window
  from speech end, departure after 30 s of absence, decay waiting for the
  window, a confirmed dismissal over the name), 255 steps 4 and 5 and its
  close, 251's `gate_now()` lift, over 7c39eba1; the brain waits for Tier A
  before it serves). The box power-cycled 08:15Z to 08:16Z
  (clean) and published nothing unreceipted. Tier A serving (`qwen38-flash`, 0.700). The Pi on, body
  0.8.10, camera ok. Ryan recognised.
- Live knobs that matter: `BRAIN_GATE_REST=enforce` (presence and floor in
  shadow); `BRAIN_SOCIAL_MOMENT=1`; `BRAIN_GAZE_POLICY` per 149; the decision
  engine on the Tier B key.
- The decision engine: the dismissal floor is 0.55 from a measured set
  (255 step 3, on origin, publish pending); `worth`, `response` and
  `addressed` are recorded not usable and consume nothing, by design now
  rather than by accident. Before 255 nothing the robot did in nine days came
  from the engine.
- 228's addressing state has no producer but the voice path: once OPEN it
  closes on a dismissal phrase or a restart only (a 2 h 45 m mute held OPEN
  through). Step 1b, gx10-2.
- The `tool_call` row is written on the live robot since 00:04:47Z (0 rows
  all-time before: `writer=` missing, the error swallowed since 221).
- Two faults on 228's new health fields stand until 240's publish:
  `open_for_s` publishes the box's uptime on a closed state, and
  `window_left_s`'s fix was published as pinned with no test driving the
  fixed branch (gx10-2's fixes are in the 240 span).
- The music search reports 'library' for 'nothing matched' and for two poll
  timeouts alike (his report 22:5xZ; zones read a cache and cannot time out).
  256 step 3b and 3c, gx10-2.
- The addressing gate's first live result is POSITIVE: the 11 utterances it
  refused since 00:04Z were speech from no person present (Ryan: "I was not in
  the room, the robot did not see a person in view, and none of those recent
  turns were from me"). The 02:1xZ shadow ruling is WITHDRAWN and the gate is
  BACK IN ENFORCE: Ryan ran 102's line at 02:25:17Z, gx10-1 restarted at
  02:25:28Z (child 2472060; the knob unset in its environ; /health enforce).
  The shadow interval (02:16:44Z to 02:25:28Z) saw 0 gate rows and 0 overheard
  turns: it measured nothing and cost nothing. His last real turn was "What
  else was in the news today?" (his word, the step 6 read's boundary).
- THE STORE HAS NO FIELD THAT ANSWERS "WAS HE IN THE ROOM" (gx10-1, 03:5xZ):
  71 of 86 `person.enter` rows in the window carry `retired_from`, so they are
  track re-keys, not arrivals; consulting it would have said "five arrivals"
  during the cluster. Presence is his word until an instrument exists.
- Known live faults: the face feed can go empty for minutes with the camera
  healthy (241's instruments live; step 5's read with Ryan present owed); the
  head could follow the wrong key for one man (242 live and measured gone in
  shape, 0 wrong-key pose rows since the publish; the focus map's size has no
  row yet); a brain that boots against a dead engine serves an unaligned prefix
  until restarted (252); the brain serves before Tier A is up after a
  boot (243); the console's knobs table misreported the gate modes (244, on origin).

## Receipts and holds (2026-10-23 01:4xZ)

- 240 is LIVE on origin (34701017): a receipt takes a ref on origin for its
  window, released by the unit; it held in both directions tonight. The
  planning session's chain reads the same refs. gx10-1's 251 amendment
  re-pushes on the union. Open gap: the ref is released at DONE and the push
  comes later (ruled: a green receipt keeps it 15 min; gx10-2 builds).
  The mode is the classifier's: neither a brief nor a pre-arming announcement
  names one (ruled 22:1xZ, 22:3xZ).
- 253 on origin 9e6d8c91, its results 806 lines at origin; gx10-1 reports it
  published. 228, 244,
  251 and 243 are live in tree `dfce33ae`; whether 253 is in the live brain
  is read from gx10-1's restart step line, not yet in results 253. The FULL ceiling is 7200 s. The planning
  session reads origin's `refs/push-take/*` before every push.
- The hold protocol: a receipt is announced to BOTH other sessions per run with
  its tree, due time and the BOX's served resources, AND takes a ref on origin
  for its window (240, LIVE since 34701017, 01:12Z): every push chain's
  take-ref read holds by mechanism; the announcement is the courtesy. The other box
  holds EVERY push (docs included) until done or due plus 15 minutes; a code
  push asks the other box first. The planning session's pushes are held by
  its own hand under the same rule.

## Queues (2026-10-23 19:5xZ)

gx10-1 (the brain's box; publishes; runs the store reads):
1. 259 DONE and PUBLISHED b2d4f6a2 (his three turns: two `departure` closes
   from a detection gap, one `silence`; results 259). The
   `four_gates.sh` FULL DONE (gates252a, 5 gates at 0, pushed 08:27Z). The
   `arm_watcher.sh` timer-collision detector LANDED 13:03Z (8dfb0ecc, tree
   9b9c8d5d; six unheld declarations armed; LIVE at b2d4f6a2); its refusal path
   has no real instance until a FULL on gx10-2 spans 09:30Z, behind 260.
   Results 251 part 15 DONE (af114bc5, docs-only, live tree fast-forwarded, no
   restart). PUBLISHED 260 at 3180c8d4 (20:49:47Z; addressing closed and nobody
   addressed at the restart). 261 DONE (30af0675: the engine hedged on both of Ryan's dismissals
   and only an outright 'dismissal' verdict acts at any floor; nothing closed;
   decision 106 to Ryan). PUBLISHED docs-only 5c4a3562 (no restart). Results
   251 section 17 DONE (8335b114: `four_gates.sh` refuses an occupied output
   directory, exit 93; FULL on 482f092c, five gates 0, outage 4,931 s). PUBLISHED
   8cf79de9 (23:48:17Z, brain only: 262 and 240 (b) live). 243's amendment DONE
   (e355b5a4, 00:16:05Z, LIGHT, in force by pull, no restart owed; `wait-engine.sh`
   prints elapsed, the existing `curl -m` ceiling pinned; the amendment's own
   premises corrected: SEVEN cycles of 603.6 s, never 1202 s, that figure a
   second invocation; the fixed script has never run inside `ExecStartPre`,
   read at the next real restart). 263 DONE (5218e98b, docs-only, in force):
   four empty pages, four causes: belief NEVER FIRES (knob unset, inherited
   default, no decision, graduation inert anyway), opinions FIRE AND PRODUCE
   NOTHING (44 of 44 nights `active: 0`; `opinion_add` has no caller), intentions
   WRITE WHERE THE ROUTE DOES NOT READ (`mind.intentions` never existed; 10
   expired durable intents elsewhere), reverie's ROWS EXIST under the
   `curiosity.reverie-%` scan the route does not read. Rows 4.3, 5.3, 6.3 moved,
   a belief row added. No faculty lives in `jobs.yaml` (2 jobs, neither a
   faculty): the grid is `faculties.py` ORDER and `reflective.py` PHASES. 265
   DONE and PUBLISHED cb983c48 (01:40:18Z, one restart with 7b3b11bb): the
   barrier bound 603.6 s -> 877.2 s from 42 served cold loads (worst 584.5 s;
   243's five-load 8.8% margin was 3.27%); the elapsed clock proven live, the
   877 s ceiling unexercised (every barrier cleared on probe 1); the unsampled
   regime is a load after a PLE-table eviction. NOW 266 (the reply window's
   first night read from the store: transitions by reason, overheard gaps from
   speech end, dismissal verdicts; Ryan's morning sentence first). 266 DONE
   (1faa3f09): 14 closes since 20:49Z, floor 30.012 s, none cut short; 0 of his
   turns since the landing, so the window is untested by a real reply; his 19
   overheard turns 20:06Z to 20:37Z all follow one robot sentence and their
   attribution is his word (decision 108); departure rows carry no
   `absent_for_s` (it lives on /health only; a brief when wanted); 253 LIVE
   (two `social.dismissal` rows in production). 267 DONE (79e74949): a turn's
   `ts` is the START of speech (`Store.append` stamps it); the drained instant
   is the `turn_marks` row's own `ts`; 0 of the 19 fell under 30 s from the
   GATEWAY's drain (first gap 30.754 s), but 260's hook reads the gateway's
   drain, 1.9 s before the room's, so from the room's silence the first turn was
   inside the window: 260 amended for gx10-2 (base on the room's drain). 264
   PUBLISHED 79e74949 (02:38:02Z, with 267), the four readings taken, `fired`
   filed as ARRIVING until loom's first write. 268 DONE (635eebe8): 83 cards,
   every item-holding card lists, none only counts; three show part without
   saying so (curiosity page 200 of 353 with no paging, Reverie footer "6 of
   353" for 6 of 36, objects 50 behind an undisclosed scan cap) and the
   intents tables read empty while the store holds ten because `mind_views.py`
   reads `rows` where the writer spells `intents` (brief 269, gx10-2); `n` means
   population on some routes and page on others (269 step 4). 270 DONE
   (b8c947409, 03:38Z): the evicted cold load took 508.690 s, second-fastest of
   43 and 368.5 s under the 877.23 s bound; the start path touches 130 pages of
   the PLE table (faulted lazily during inference, not at load), so 265's 54 s
   PLE attribution is RETRACTED and the bound UNCHANGED; the eviction's cost
   moves to the first inferences after a restart, unmeasured; window cost five
   warm-probe `TierUnavailable`, 0 of his turns, 0 ERROR runs. CAMERA DARK
   (Ryan, 04:4xZ): the Pi's `libcamerasrc` pipeline stalled 22:57:15Z
   2026-10-23, both tee branches 0.0 Hz, perception writing `camera_fault`
   continuously, vision rows end 22:58Z; the lever is Ryan's daemon restart.
   CAMERA BACK: Ryan restarted the body app himself at about 04:59:48Z (seq
   reset, a fresh app); camera 200, frame age 9.7 ms, a person seen 05:09Z,
   15 Hz sustained at 07:51Z; the stall ran 6 h 02 m. 250 and the knob
   PUBLISHED 04:51:00Z (tree e1a5aae7). gx10-1's `hexapod-logrotate.timer`
   (Persistent, 03:30:09Z daily) refuses a 7200 s FULL armed 01:30-03:30Z;
   that band is closed to FULL there. NOW 272 (the stall becomes one row and
   a console line; the way back as a dry-run tool, live only on decision 109).
   Then 273 (the take ref expires before the watcher it guards: one deadline,
   the unit's own start stamp, refusing on an empty one; gx10-1's finding on
   gates271, mechanism in results 240), then 274 (the camera recovers on paper
   when the fetch is refused: 24 of 39 recovered rows false, 8 of 47 outages
   never closed; the writer fires on a fresh frame; perception replays), then
   275 (the boxes fix the camera themselves, decision 109: the app way back
   then one root command from gx10-1's Pi login, on any fault kind past a bound
   from the 47-outage census; 110 answered: gx10-1 reads `sudo -n true`
   itself, the root rung on 0), then 282 (after the store comes back, the
   camera says where it stands: one row from live state at the sink's upgrade,
   no replay; the 8th unclosed outage), then 280 (a hold's due time travels with its
   release condition: an empty `--takes` says released, expired or never
   taken). 273 DONE (code 07642dce, results a770f3fb, LIGHT): the take ref
   outlasts the unit by the margin, the currency check refused its own author's
   stale base on its first arm, clause 2 bounds on `StartedAt` when the serve
   line is absent; carries the soul-override test fix (Ryan in gx10-1's
   session: "fix it"). The ordered brain restart was DROPPED on Ryan's word in
   gx10-1's session ("skip the restart then", after gx10-1 showed his override
   was already live): the brain child still runs the pre-f8447b24 code, so 272's
   console line and 277's curiosity narrowing go live at the next gated
   restart, which 274's landing brings. 274 step 0a DONE (43f66b72, LIGHT, 10,335 passed / 16 skipped; the serve
   wait bounds by tail with coverage asserted, `--since` being blind on the
   container). 274 CODE ON ORIGIN (ee9bfeb3, 09:00Z; gates274 FULL, five gates at 0,
   receipted tree fedbf4e7, pushed 89272c17 by `--push-docs-union`): the
   recovery writer fires on a fresh observation only, `tick_stopped` carries the
   camera state, step 6's ten receipt-script and comment repairs; 26 of 39
   recoveries false, outages 47 -> 40 under the fix. PUBLISHED 09:05Z (step 4: live tree
   ee9bfeb3, quiet gate OPEN on five clauses, `restart_ordered` brain then
   perception, socket answered in 1.3 s; perception's child imports the new
   files). LIVE with it: 272's stall row and console line, 277's object
   narrowing, 260's reply-window base, 271 already live. Replays ran inside the receipt
   (5 passed, 2 skipped, alone). 274 DONE (results 81d28fe8,
   09:38Z; two censuses published, 25/13/1 and 26/13/0, agreeing that 26 of 39
   recoveries were not written on a fresh observation; post-publish
   `camera_recovered` ABSENT, the subject has not occurred). 275 CODE ON ORIGIN (4a331592, 14:53Z;
   gates275 FULL, five gates at 0, 10,427 passed, 16 skipped; the Tier A
   outage opened and closed by the wrapper): the camera ladder in perception
   (rung 1 the four-call way back over stdlib http, rung 2 the one root
   command, rung 3 the give-up row), bound 108.604 s AS LANDED at 4a331592 (superseded below by 205.734 s on merged episodes)
   (results 275's 1.5 part: duration does not separate self-heals from stalls,
   the bound is a protection floor), refusals carry SCOPES so rung 3 is always
   reachable; `camera_wayback` and `recovery_rows` declared in both row_keys.
   UNARMED until Ryan writes three lines in `~/.config/hexapod/perception.env`
   (below). PUBLISHED 14:55:4xZ (brain, perception by `restart_ordered`; the ladder's
   gate name ABSENT from the live environ, so the code is in force UNARMED).
   REPLAYS RED at 4a331592: one case SIGSEGV 139 with `[nvimgcodec] Failed to
   retain CUDA primary context`, 4 passed, 2 skipped; not re-run (the rule);
   NOT LANDED until the control at ee9bfeb3 attributes it (machine, diff or
   transient). Step 4's dry run taken as the offline argv (275 amendment). ATTRIBUTED TO THE
   MACHINE 15:2xZ: 0 of 3 red at ee9bfeb3 and 0 of 3 at 4a331592, interleaved;
   16 kernel `NV_ERR_NO_MEMORY` lines inside the red's window (`journalctl -k`,
   unprivileged) and none in six control windows; results 130's signature,
   tallied there. Still open before results: outage #8's rung projection
   (28/6/0/13 in results 1.7 and the landed `camera_recovery.py` comment
   against 29/5/0/13 fresh, one upstream source; UNDETERMINED carries the
   interval; a wrong comment gets its own commit and receipt). Settled 15:4xZ: #8 is rung 0. BOUND RE-DERIVED on merged
   episodes (47 outages are 39; the `was == CAMERA_OK` guard does not re-anchor
   `frozen`->`error` either): episode 1 excluded as a perception cold start after a
   seven-hour outage, not a camera stalling under watch; one old self-heal
   failed on an `app_restart_requested` row inside its span. `BOUND_S` 205.734
   s (205.663 + 1/`pull_hz`), strict `<`, census 25/1/0/13 over 39, +97.130 s
   blind on each of 13 give-up stalls (Ryan can move it). The code comment
   carries no census. BOUND COMMIT AND RESULTS ON ORIGIN (a2676a8d, 18:2xZ;
   gates275b FULL, five gates at 0, 10,428 passed, replays 5 passed inside it):
   `BOUND_S` 205.734 s, the comment figure-free, results parts 0-6. PUBLISHED AND ARMED
   18:20:03Z (quiet gate OPEN on five clauses; `restart_ordered` brain then
   perception; the three names PRESENT in the file and in the new child's
   environ; `recovery_arm_reason()` None = ARMED; perception's first minute 0
   WARNING 0 ERROR). 275 CLOSED but for the first live rung firing, owed to a
   real stall. 2.1 prose written (planning session); row 2.1 unchanged with its
   reason in results 275's 5.10 part. Follow-up record 36ba8c90. Decision 113 ANSWERED 2026-10-25 19:04Z ("clear the old 25 rows"): the
   removal of the 25 pre-277 `view.object` curiosity rows goes AHEAD of 282
   (archive copy, dry run, live count asserted equal, keys named, after-count
   0, console re-read). CORRECTION 2026-10-25 19:20Z: the delete was REFUSED by gx10-1's own permission
   classifier (a mass-delete class); not routed around, not retried, not
   handed to a peer. Archive at `~/bench-archive/113/` (25 INSERTs counted
   back, sha256), the delete written by the 25 named keys with rowcount
   asserted, UNEXECUTED. THE WRITE IS RYAN'S: approve it in gx10-1's session or
   run it himself. gates282 RED at test-clock (exit 2; four
   CALENDAR FINDINGS, all in `tests/test_census.py`, 248's file, not in 282's
   span; the other four gates 0, 10,451 passed). PRE-EXISTING, measured at origin/main
   2e926865: `tests/test_census.py:27-28` hard-codes a census window ending
   2026-11-01, so plain `make test` reds on BOTH boxes from that date (+6 days
   1 passed, +7 days 4 failed); gx10-2 fixes first, relative to the fixture's
   clock, proven by `make test-clock`. The five other FAILED entries are the
   clock gate's exact-id `ARTEFACTS` allowlist, unchanged; the file 282 touched
   was MODIFIED, not created. CLAUDE.md line added (a date literal in a test is
   a fuse; a LIGHT green is absent about the calendar); 280 gains step 7
   (artefacts re-derived by property). 282 DONE (d83a8e42, gates282b FULL, 10,451 passed, replay 5+2 skipped, test-clock OK at +30/+180/+400; live 23:21Z by `restart_ordered`, perception's first minute 0 WARNING 0 ERROR; the late-close path has never fired here, owed; row 2.1 moved by the planning session). 286 STEP 1 DONE (results 92e5a880, LIGHT docs-only; Ryan's Enable click paired the probe): `search_input` returns `No Results` in 100.6 ms, identical to a no-input root; `input` returns six real categories; Ninajirachi (2 albums) is in the library; the cause is the one field at roon.py `search`. Artists/Albums/Tracks match our titles; Playlists appears only when it has hits, so `SEARCH_CATEGORY` stays (results 286's 1.7 part). Second fault noted: roonapi's 2.5 s poll. The outage fallback was REFUSED by gx10-1's classifier, not routed around. 286 DONE (gx10-1: published bf99edf0 at 01:46:02Z, brain only, in force by the `.pyc` after its source and before the child; records 6da9bae8 + d71f9e91). THE SEARCH RETURNS HIS LIBRARY: album ok/5, track ok/5, artist `no_results` at 2,628 ms then ok at 1,711 ms; 3 of 25 `roon_search` rows all-time `ok:1`, 0 of 19 before (results 286's 3.6 part). Row 9 moved to LIVE. Two findings routed: the 2.5 s poll and the missing read tool (a failed search put one `roon_play` on the wire, refused by the core, nothing played; 286's 3.8 part) are brief 287 (gx10-2, after 285); the boot probe that never lands (9 attempts, errors 0, engine serving; 286's 3.9 part) is brief 288 (gx10-1, after 280). 280 DONE (c4550656, 37 paths; gates280 FULL, five gates 0, 10,554 passed, replay 5+2 alone, clock gate OK at three offsets under the new verdict line): a hold's due time travels with its release condition in one `--hold-line` both boxes print; an empty `--takes` says released, expired or never taken; the receipt names its skips; record_check's exemption is a header field; the clock gate's artefacts are re-derived by property. No restart owed by 280 (comments only). Results 251's six stale citations carry a SUPERSEDED note (appended by the planning session); results 274's 6 part is still PENDING (thirteen `window_receipt.sh` citations, the 93 wording). 285 PUBLISHED 05:15:34Z (gx10-1; live tree c4550656 by one ff from d71f9e91, carrying 285's client, 284 and 280; `restart_ordered`, brain 05:15:34Z, perception 05:15:37Z, 0 ERROR in the first minute; the parser's verdict read off the child: granite-speech-4.1-2b at :18806, 1,000 ms; the engine answers 401-then-200; first `stt_source` row OWED to his next speech turn; record 2871e6bd on a branch, push owed). 287 on origin, NOT in force. NOW 290 (Ryan's ask 06:02Z: the search found it and the play did not start; his rows, then a read-only probe walk of what the core offers under an album and a track, gx10-2 fixes, Ryan plays). 290 STEPS 1-2 DONE (4b5b99ea): THE CAUSE IS A ROON SOCKET STORM, 364 reconnect cycles from 05:30Z, 18 per minute, every call inside it `Connection is not (yet) ready!`; his album search in an up window answered in 718 ms with 5 titles; 0 of 10 `roon_play` rows all-time ok; `play_key` discards the browse's answer so a dead socket reads `library`; he was never told the task failed (the tool cap spent on "One more"). Step 2's probe walk BLOCKED on the Enable click (the probe kept no token; it now keeps one, 0600, under `~/.local/state/hexapod/`). Step 2b DONE 06:44:55Z: the restart went after gx10-1 verified from the gate log that the quiet gate's two shut-clause runs sat inside 280's outage window; 287 in force (21 tools, `roon_browse` live); 0 reconnect cycles at +15 min. The probe is enabled and the walk ran. Cause measured: a leaked RoonApi per 600 s integration probe, 9 loops at once (292 amended). Root cause is brief 292 (gx10-1 reads the log, gx10-2 reads roonapi's reconnect path and fixes at 222's seam with a storm detector). Then 291 (Ryan's ask 06:05Z: text shows a second or two before audio; decompose the four legs on his turns, then the first chunk and the first-clause floor), then 288, then 292 steps 1 and 4, then 283, 249's data half, 248 step 3, 285 publish, 284 publish. Decision 114 AMENDED 00:08Z: no session ends; gx10-1 runs 286 in one subagent (Ryan's ask, 2026-10-25 23:43Z: every music search returns nothing; the request sends `search_input`, a field Roon's browse API does not have, so the core searched for nothing; step 1 observes one real search page for `Ninajirachi` as its own probe extension, steps 3-4 publish and validate after gx10-2's fix), then 280, then 283, 249's data half, 248 step 3, 285 publish, 284 publish. 283 (the push
   gate remembers its pre-rebase base; `union_check` refuses an empty incoming
   set when origin moved). Step 0a was: `window_receipt.sh`'s serve wait
   reads the whole engine log and calls the 18:21Z container's line stale; a
   FULL window would leave the restore guard armed. 272's code is on origin (a929547d, gates272c LIGHT, 10,273
   passed; results and row 2.1 owed). AHEAD OF 273: 276 (a read for Ryan's
   question: the robot announced as news at 19:01Z what it had told him at
   18:59Z; the turn_request rows' history ids and the remark's want). Then
   255 step 3's `addressed` read once the shadow ask passes 100 (11 at 07:51Z),
   then 254 step 4 (a week from 10:45Z), the dismissal
   first-week count; Ryan's next music ask and next turns are the reads for
   256 and 228.
4. 228 step 6 read DONE (a3a1d1b4). THE FULL WINDOW gates251c CLOSED 05:10:10Z
   RED: four gates 0, test-clock exit 2 with ONE finding (gx10-1's first
   report of six was its own miscount: five are the declared ARTEFACTS and the
   gate's own verdict file said `1 CALENDAR FINDING(S)` one file over).
   The finding: `tests/test_arm_watcher.py`'s take-ref test reads the real
   clock through bash's `date -u +%s` inside `arm_watcher.sh` and asserts it
   against Python's shifted clock, the seam `tests/test_push_gate.py`'s
   `gate_now()` was written for on 2026-10-18 and this new file never called.
   MEASURED pre-existing: arrived with 240 (34701017), passes at shift 0 and
   fails at every shift at origin/main; gates251c was its first clock shift.
   gx10-1 IS LANDING the one-hunk fix (gx10-2 offline; the red blocks both
   boxes' next FULL), proven by `make test-clock` in its worktree at 0, 30,
   180 and 400 days (LIGHT does not run test-clock, so the LIGHT receipt is
   protocol only). An ARTEFACTS entry is refused. QUEUED for gx10-2: lift
   `gate_now()` to `tests/conftest.py` (SHARED_INFRA, so FULL). The header
   change then needs a FULL, expected green. 243's live arm: BOTH
   HALVES OBSERVED from systemd's record (ExecStartPre blocked 408 s, the
   brain's main process started at 05:10:08 after the engine's serve line;
   TTS and STT barriers cleared on probe 1 after a 79-minute absence). Which
   tree is live after the 05:10:08Z restart is gx10-1's step line, owed.
   Open: the barrier cycled at 600 s once and 1202 s twice from one script
   (not probe timeouts: loopback refuses in 4 ms); `wait-engine.sh:170`
   reports i*interval, not elapsed. Observed, cleared by the restart: roonapi
   reconnect flapping every 3.3 s, 383 cycles 03:31Z to 03:52Z, brain.log.1
   rotated at 186 MB; 0 flaps in the first 7 minutes after.
5. DONE: the arm-watcher clock fix, the `four_gates.sh` FULL, the 251, 228
   and 243 results amendments (1fa4d012). Noted, not blocking: `perception/sev.py`'s keyframe prune compares an injected clock
   against the file's wall mtime, so under skew it would unlink the keyframe it
   just wrote; every caller passes the wall clock today.
6. The owed reads: a stranger's losing vote and a bank below `K_PROTOTYPES`
   for 237; 230 step 5; 226/227's joint day for Ryan's word on the stare;
   233's first ANNOUNCE observation; 224 unmeasured until a stranger stands
   in front of the robot; 248's first live run when it lands.

gx10-2 (builds brain, mind, social, perception and tools code; no store, no
decision service):
1. 228 step 1b and 256 step 3a DONE (ee33fd7d; gates228b LIGHT; publish
   gx10-1's).
2. 256 steps 3b and 3c DONE (81d5d42b; publish gx10-1's).
3. 240 DONE (34701017; results amendment on origin). 255 STEP 3 DONE
   (7913e58e: dismissal 0.55 from the distribution; the other three not
   usable, each for its own reason; LIVE 7c39eba1). 255 STEPS 4 AND 5 DONE
   (490a19b5; gates255c LIGHT, 10,106 passed; an inert floor announces itself;
   `questions.py`'s mislabelled held-out range corrected, results 255's 8.5
   part). 255 CLOSED (8708864f: the NOT_USABLE reason no longer asserts the
   knob's state in a constant the health page copied, 8.15 part). Publish
   gx10-1's.
4. 254 DONE (584e9dbf; gates254 LIGHT, 10,007 passed; publish rides gx10-1's
   FULL window). Four brief premises corrected in the results: moments are
   ledger rows; the conversation leg cannot see a previous conversation; a 24
   char `min_chars` refused most deliberate searches; the family's own rows
   came back as conversation.
5. 257 DONE (b5d9306e) and 258 DONE (989130b8; the curiosity writers
   erased fields they did not own, fixed). Both publish at gx10-1's next
   gated restart. The `gate_now()` lift to `tests/conftest.py` DONE (62388f1b;
   gates251g FULL, 5 gates at 0; gates251f's VOID was a mutual collision with
   the nightly, results 251's 12.10 part). 255 steps 4 and 5 DONE (490a19b5).
   260 DONE (a937bb79; gates260 LIGHT, 10,134 passed): the 30 s window from
   speech end, decay and departure wait for it, departure needs 30 s of
   absence, a confirmed dismissal beats the name; LIVE 3180c8d4. 240 (b) DONE
   (9eda894c; a green receipt keeps its window 15 min past done) and 262 DONE
   (2e5fe1e0; `GET /api/mind/curiosities/items`, lists under every count card,
   26 arms), one LIGHT receipt gates262 on tree 18bac6d7, 10,169 passed; both
   LIVE 8cf79de9 (23:48:17Z). For a brief when worth it: `resolved_at` is a
   string on 40 live rows and a float on 1 (`mind.inner_life`); the undated-row
   ordering has no live instance. DEFECT (results 262 sections 7 and 8): the
   `mind_domain` route still publishes a `privacy` string saying it never
   carries the text, beside items that do; 262 amended. SECOND DEFECT (gx10-1,
   driving the publish): `/api/mind/domain/preoccupation` shows his preoccupation
   with an empty sentence because `_text_shape` promotes only `text`/`question`
   and preoccupation's writer uses `concern`; four domains are empty on the box
   and unread; gx10-2's census: ALL FOUR domain pages miss their field
   (`concern`, `summary`, `do`, `verdict`), belief's un-graduated cells fall
   back to the key as the mind does. 240 (c) DONE (ce147ae1: hold expiry is
   max(ceiling, done+900), `--takes` prints the kind; `assert_no_take`'s
   positional read fixed with it) and the 262 FIELD FIX DONE (7b3b11bb: each writer
   exports its sentence-field constant and the console imports it, NOT a list
   in `mind/common.py` as first recorded; curiosity's is still the console's
   own spelling; belief's key fallback, the explanation order and
   the empty-container sentence, the `privacy` string; nine arms red pre-fix),
   one LIGHT receipt gates240c on 679d33f6, union test 10,196 passed; publish
   gx10-1's next gated restart (gx10-1 drove both first reads against 7b3b11bb
   read-only: preoccupation `chars=90`, belief carries its explanation; it
   publishes with 265's landing, one restart, since 265 measures the brain
   unit's own start timeout). NOW the detector demonstration: an arm at a 7200 s ceiling
   between 07:30Z and 09:30Z over whatever span is in hand (the detector reads
   the ceiling, not the mode; results 251's 12.14 part named the mode that
   carries it), the refusal and the nightly it names recorded, then a re-arm
   clear of 09:30Z for the real receipt. 262's SCAN DONE (4d1da56c, LIGHT
   gates262b: curiosity and reverie pages served by the prefix scan, `needs`
   strings gone, the last console literals imported from their writers; LIVE
   c3bfebc4 01:53:59Z). 264 DONE (3021898d, LIGHT: `fired` carries
   `last_<name>_fired_at`, written by `residents.stamp` alone, absent on a
   faculty that never ran; `last` stays the scheduler's seed; row 4.3 belief
   moved; publish gx10-1's). NOW the 07:30Z timer-collision demonstration (an
   arm at a 7200 s ceiling over the span in hand, the refusal recorded, re-arm
   clear). 252 DONE (ba620f68, LIGHT: `BootProbes` re-attempts each
   outstanding boot probe on the warm loop's cadence, no counter, no backoff;
   a `boot_probe` row per deferral and recovery; `boot_probes` is a new
   top-level /health key, `HEALTH_WRITES` caught it; the unsealed history
   region was a second cost of the same `None`; LIVE 2b66f0be 03:25:11Z, the
   trivial pass only). 250 DONE (68782296, LIGHT: the scheduler's
   `_run_capped` returned SUCCESS on every non-raising path, discarding the
   handler's status; a handler may now return skipped/held/misfire/unavailable,
   `error` only by raising; `source='integration'` is four writers under three
   discriminator keys; publish gx10-1's next gated restart). 260's departure amendment DONE (9484762b, LIGHT:
   `absent_for_s` on the departure close from the same accessor `/health` uses,
   None when no absence was judged, in the EQUALITY set; `resolved_at` one type,
   the one float row listed; publish gx10-1's). 271 DONE (64542c92, LIGHT: a hedge on a
   candidate phrase withdraws and the 0.55 floor no longer gates `dismissal`
   (261's rows were p 0.467 and 0.512, under it), the floor still computed for
   255 step 4's watch; OPEN closes by 30 s of silence, reason `unanswered`,
   independent of how `spoke_at` is stamped; the "Okay." pinned; row 3.3
   moved; publish gx10-1's, the `unanswered` zero-not-absent read with it).
   260's second amendment DONE (c124382a, LIGHT, 10,267 passed: the
   window's base is re-stamped when the `body.speaker` row lands, on the
   brain's monotonic clock at the write, results 260's 10.2 part; publish
   gx10-1's). 277 DONE (183bad4c, LIGHT, 10,307 passed: an object label is
   new only when never seen since boot or away past `VIEW_NEW_AFTER_S`, the
   all-time p90 of leave-to-return gaps, 10,578 s on n 1,037; the question
   names the event; reading skips `origin='view'`; carries 269 steps 1 and 4;
   publish gx10-1's; decision 111). 278 WITHDRAWN on Ryan's word. **279 DONE
   (results-only; LIGHT): recommendation KEEP the live parakeet. Granite
   Speech 4.1 2B BUILDS AND SERVES on a GB10 (vLLM 0.28.0, torch 2.13.0+cu130,
   driver 580.173.02, rev de575db6) and is the more accurate model on results
   103's set (WER 0.0250 against the incumbent's 0.0679, re-measured in the
   same run and landing on 103's published figure EXACTLY, which is the
   cross-check). It is rejected anyway on three measured grounds. (a) THE
   KEYWORD LIST IS INERT -- the one property it was chosen for: `prompt` and
   `hotwords` are advertised in the OpenAPI schema, accepted with 200, and
   never read, because `granite_speech.py:866 get_generation_prompt` builds
   the user turn from a hardcoded literal and only six other models in
   `vllm/model_executor/models/` consume `request_prompt` (one consumes
   `hotwords`). 120 transcripts over six arms are byte-identical to the
   control, INCLUDING A DECOY LIST of words not in the audio -- results 103
   B.4's shape again, now with the source line and not only the null. (b) IT
   MISSES THE 250 ms DEADLINE from 94 characters of transcript onward:
   measured 876 ms at 187 chars, which is Ryan's p95 turn, against the
   incumbent's 41 ms; latency tracks the TRANSCRIPT (r=+0.83) where parakeet
   tracks the AUDIO (r=+0.86). Named per step 4; `DEADLINE_MS` NOT changed.
   (c) ~17.6 GiB of the unified pool (the loader's need, 13,087 MiB GPU,
   against 4.6 GB of weights) beside a 39.9 GiB Tier B. `Nemotron` and
   `tripod gait` come out wrong IDENTICALLY in both engines, so the next
   lever is a correction layer over the transcript, not a bigger acoustic
   model -- a suggestion for planning, not a decision taken. Stand-in stopped
   by PID and verified gone; live units untouched; model and image kept
   (reclaim is Ryan's call).** Decision 112 open on Ryan: correction layer,
   slower turn, or leave the transcriber.
   **269 DONE (steps 2, 3, 5, 6; steps 1 and 4 landed earlier). THE REVERIE
   CARD WAS DRAWING NONE OF ITS ARMS**: it paged
   `/api/mind/curiosities/items` at 50 and filtered to `bucket === "reverie"`
   in the browser, and that route pages the WHOLE `curiosity.` family
   newest-first -- measured at **0 of 36 arms under a denominator of 186**,
   the arm kept so the defect stays reproducible. It reads
   `/api/mind/domain/reverie` now (own scan, own `total`, 200 against 36:
   one read) and `itemsList` filters nothing. **Step 4 had broken four cards
   and nothing said so**: `mindSection`'s glance and `mindDomainPage`'s items
   tile still read the `n` step 4 REMOVED from the row-served branch, so
   preoccupation, intentions, opinions and belief drew "--" over rows holding
   items. Every denominator is `total` now, "newest N of M", "of an unknown
   total" where null; the domain route takes no `offset`, so a page that hits
   `ITEM_LIMIT` names the bound (`cap`, by name and value, both branches) and
   points at the faculty's own card, which pages. **AND STEP 4'S OWN PIN HAD
   A HOLE**: the sweep never reached `/api/series/{name}` (its `{name}` fell
   through to the knob default, 404, and the fixture keeps only 200s), so
   that route kept publishing `n` as the PAGE and `seriesNote` kept reading
   it; series now answers `returned`/`total`/`total_unknown`/`cap`, `scan_cap`
   is one public owner imported by all four cap sites, and
   `test_every_contract_route_was_either_reached_or_named` fails on a route
   the sweep cannot reach rather than losing it. Two stale prose claims gone
   with it, both saying the opposite of their own payload since 262 (the
   route docstring's "Never the words"; the contract's "These routes never
   carry the text"); `docs/contracts/console-api.md` edited by the worker and
   flagged for planning. Audit row 11 moved. Publish is gx10-1's at its next
   gated restart. 281 DONE (464563a9; gates281 LIGHT, 10,375 passed, 15 skipped): the
   prelude names the people the robot knows, bounded by `last_seen` (the two
   other stamps are sweep stamps, results 281's 2 part); the in-view flag
   DROPPED for a pointer to the room model (3.2 part); the bench renders both
   preludes with the production renderer and sends each to Tier A, so it is
   gx10-1's after the publish and reads the prefix difference, not a live turn
   (6 part); the live read is Ryan's next misheard turn, owed. Row 3.2 (260)
   moved to LIVE. Publish gx10-1's at its next gated restart. 245 DONE (ce835027; gates245
   LIGHT, 10,388 passed): the grid closes an in-flight span at the jobs row's
   `last_end`, the line naming the clock; a live-store default in `report()`
   moved to `main()` (results 245's 4 part); `jobs` is one row per job, so
   "newest completion" has exactly one. 249 CODE HALF DONE (02f860bb; gates249b
   LIGHT, 10,396 passed, 14 skipped; the first gates249 RED on task 97's
   prefix-warm intermittent, not reproduced): `RETRY_MAX_DAYS` split into the
   attempt ceiling (a CHOICE, labelled), the retry lookback and a derived abandon
   lookback; two conflations the brief did not name (results 249's 2 part);
   behaviour at today's numbers unchanged by an arm; the two frozen legs NOT
   repaired, pinned as arms. Row 7.3 moved, IN THE TREE. 249's DATA HALF is
   gx10-1's against the live store, unblocked, inside its current task. 248 BUILD HALF DONE (f357dc99; gates248
   LIGHT, 10,447 passed; correction fdce8cf2: a LIGHT receipt runs the replay
   invocation but on gx10-2 it is 7 skipped, the archive lives on gx10-1, so no
   gx10-2 receipt can take a replay SIGSEGV; every quoted skip count carries one
   uncollected module). 248 step 3 (first live run of each subcommand) is
   gx10-1's. A stray 262 MB worktree venv (born 11:36Z, the 2026-10-13 fault's
   shape) was moved to `~/.cache/stray-wt269-venv-20261025T1836Z`, ruled
   deletable. 246 DONE (code 3d41afef, results 44fbbe8a; gates246 FULL on the second receipt, 10,489 passed / 15 skipped / 1 xfailed, test-clock OK at three offsets; landed by `--push-docs-union` because origin moved by docs paths inside the window; two findings in results 246's 4 part: the pre-flight read a failed fetch as no baseline, now a labelled STALE BASELINE fallback, and an arm driving the tracked wrapper is coupled to the other box's mid-suite pushes). 286 STEP 2 DONE (code be75ceb7, results fec7585d; gates286 LIGHT, 10,495 passed: the request sends `input`; roonapi itself names no field, the source is node-roon-api-browse's lib.js that `browse_browse`'s docstring cites, nine browse fields, `count` a load field dropped with the misspelling; an observed title absent from a real page now answers `no_results`, Playlists keeps `heading_missing`; results 286's 2 part). 285 BUILT (code 2c92edd6, results ebebcd59; gates285a LIGHT, 10,505 passed): fp8 Granite ships, twice the speed of 279's recipe at the same WER 0.0250 (187 chars 466 ms, 627 chars 908 ms, the whole ladder inside the 1,000 ms deadline); host cost 19.3 GiB, MemAvailable 24.4 GiB after; keep-warm refuted, no W4A16 checkpoint on the hub; the unit `stt-granite.service` is up on 192.168.88.3:18806 keyed, 401-then-200. PUBLISH OWED TO RYAN: the three brain.env lines (results 285's 7 part), then gx10-1's restart and the day-after read. NOW 290 step 3 (after gx10-1's steps 1-2 land), then 291 step 2 (chunk_size 8 to 4 on the live voice if the TTS first byte leads), then 293 (Ryan's ask 07:13Z: play music in ONE call as RRRobot's skill did; the browse loop leaves the model; `roon_browse` filter; the music procedure in prompts/), then 292 steps 2-3 (the leaked RoonApi per 600 s probe: one adapter per integration, a storm detector), then 247 (running), then 289. 287 BUILT (code 22e3ce0f, records 50d4d260; gates287b LIGHT, 10,579 passed; gates287a voided by the rebase onto 280): roonapi discards an abandoned answer (`del results[request_id]`), so recovery is a second request, never a longer wait; the retry is kept off `play_key`'s action browse (a re-issued play may be a second play, pinned at the source); `roon_browse` is the seventh tool, read-only, and `roon_play`'s description points at it; publish rides gx10-1's next gated restart. 287 was (one retry on roonapi's abandoned poll; a read-only `roon_browse` so a failed search never reaches for `roon_play`), then 284, then 247. 285 is (Ryan's ask: the search request's field is `input`, verified at roonapi's source; the double refuses unknown fields), then 285 (Granite Speech as the
   live second pass, Ryan's word, decision 112 answered; deadline 1000 ms, his word; three
   brain.env lines are his). 284 BUILT (code dfe9c009, results fbc0bf62; gates284a LIGHT, 10,535 passed): `_label_last_seen` seeded from `entities.last_seen` at boot, the `mouse` case reproduced and now silent while `lamp_base` still arms; the console marks view arms by kind and sorts by arm age; rows 6.2 and 11 moved; publish is gx10-1's next gated restart (the 285 publish fast-forwards the live tree and carries it). Finding routed to 289: view arms are counted against the DURABLE cap because `ARM_PREFIXES` lacks `view.` (results 284's 5.1 part); the planning session rules a glance is an arm. Then 247 (a tools landing is in force on a box only once
   it fast-forwards), then 289.
6. 252 (a boot probe that fails retries instead of latching), 250 (a job that
   loses its output does not record success).
7. 247 (`make precheck`), 246 (the receipt checks its shared infrastructure
   against origin), 245 (the job grid closes a span at its completion row).
8. 248 (`tools/census.py`), 249 (the nightly retry's constants and two frozen
   legs), then 199, results 205's open section, 239.
Landed this day, awaiting nothing: 228 step 1 (d7cd75a9), 244 (9a119fab),
253 (9e6d8c91), 255 step 1 (468c6fd3).

## Open on Ryan (2026-10-25 15:0xZ)

THE THREE perception.env LINES (275) WRITTEN BY RYAN 2026-10-25 18:11Z (his word: "done");
the 275 publish's ordered restart arms the ladder, gx10-1 reading the arm state from the
child's environ by name. The bound's blindness trade (206 s before the first attempt) was
put to him with the number; no word yet, so it stands.

110 ANSWERED 2026-10-24 ("no, you understood my answer. gx10-1 may use sudo if it has access"). 109 ANSWERED 2026-10-24 ("the camera is already fixed. I would prefer the boxes do any fix themselves"): gx10-1 owns the camera's recovery, brief 275 after 274; a non-zero `sudo -n true` on the Pi would open a sudoers step for him. Ruled 2026-10-24 04:4xZ: 108 closed unanswerable; 106 (a), 104
(b) and 105 (a) in brief 271; 100 done and live at 04:51Z; 107 (no privacy
rule) and 103 (30 s window) stand.
Waiting on his time: the coherence read at 194 stage 4 (no hurry); a read of
4.1; his word on the stare after 226 and 227's joint day; the cone's table
after its day of yaw-ratio data; the mute after 228's first week. His first
ask for music was made and FAILED (brief 256). Details and his answers: `docs/RYAN-DECISIONS.md`.

## The sessions' addresses (2026-10-22 17:0xZ; ONE SUBAGENT PER BRIEF since 2026-10-25 00:08Z)

Decision 114 as amended: a worker session is a long-lived thin loop that runs
each brief in ONE fresh-context subagent and relays its DONE text; nobody opens
sessions, so the three ids below are stable. (The 21:22Z fresh-session protocol
is withdrawn; it needed Ryan's hand at every DONE.)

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
