# 462: the first day of the new behaviour, read

Brief `docs/tasks/462-the-first-day-of-the-new-behaviour-read.md`. Read-only, gx10-1's store opened
`mode=ro` over `ssh ryan@192.168.88.1`, read 2026-11-12 19:38Z-19:48Z (each query prints the box's
`now`). Scripts are `bench/462/q_*.txt` (run as `ssh ryan@192.168.88.1 'python3 -' < q_X.txt`), output
beside them. "Window" = [18:34:30.207Z, 19:34:30.207Z): his first present hour with >= 5 of his turns
after the last publish, opened by `person.enter` id 5920390 (key `id:Ryan`) (`social_window.out`).
His turns (`role='user' AND source IN ('voice','web') AND session_id='reachy'`): 5, all 19:32:21-19:33:08
(`turns.out`). Commit live: `bfefe584` (463), restarted 19:24:11Z INSIDE the window
(`brain_started` 5923209, 19:24:15Z); rows on either side of it are read as one hour, and `/health`
counters (`health_extract.json`) count only from that restart. Serves `personality.md` sections 3-5;
no audit row changed: a measurement moves none, and Part B is still to come.

## The one fact that governs the hour
The robot SLEPT through 58 of its 60 minutes and its mic was MUTED. Nap (`naps.out`): his last turn
before it 16:30:32 ("Be quiet now, robot. I'm going on a meter."); dimming 17:03:13 (`body.rest` 5912624,
depth 0.07); quiet 17:07:53 (5913823, depth 0.31); asleep 17:48:36 (5917818); a voice stir and the
17:51 restart lifted it to quiet-not-asleep 17:51:57 (5917998); console mute 17:52:04 (`robot_action`
5918010); asleep again 18:10:59 (5919216) and held across the 19:24 restart (5923210, `resting`, W 0.013).
Wake, the only one in the window: console unmute 19:32:06 (5923528); two utterances dropped at the rest
gate, `rest:stir`, "resting, no wake name" (`turn_null_run` 5923543 W 0.01, 5923553 W 0.16); stirred
out of resting 19:32:16 (`body.rest` 5923558, depth 0.2, quiet still latched); WOKEN BY HIM BY NAME,
"Robot, are you there?" (`social.addressing` 5923670, reason `name`, token `robot`, 19:32:21);
watcher's row of quiet clearing 19:32:36.987 (5923810, W 0.9999). Awake 19:32:21-end; he left 19:33:41
(`person.leave` 5924099; openness `nobody_present` 5924100). Asleep 18:34:30-19:32:16 = 57 min 46 s.
FINDING: every rest beat since the 16:36 restart is labelled "(boot)" (`mark_moment` 5917825, 5917974,
5919221, 5923560) -- the wake at 19:32:17 was his voice, not a boot; the beat carries a stale reason.

## Openings and the gate (`misc.out`, query: `social.opening` by `$.kind`, window)
| kind | emitted | before wake / after | what the gate did |
|---|---|---|---|
| attentive_episode | 18 | 16 / 2 | asleep: no occasion row; awake: 2 occasions, 20 decided each, refused `{no_drive: 20}` both (5923687, 5923848), welcome drawn 0.3274-0.835 and 0.3634-0.8298 |
| arrival | 12 | 11 / 1 | asleep: none; the 19:32:48 arrival fell inside a `speaking` decline (5923888) |
| pause_after_speech | 5 | 0 / 5 | 5 occasions (5923770, 5923841, 5923936, 5923992, 5924036): drained 20, decided 0, refused {} |
| ambient_gate, activity_change, quiet_settled, noticed | 0 | - | - |
Declines (`social.initiate` kind `declined`): `asleep` 5923217 (19:24:17), then 505 asleep to 19:32:15 and
9 `quiet` to 19:32:20 (counted on 5923556, 5923687); 5 `speaking` rows in the conversation. FINDING: no
initiate row exists 18:11:01 (5919220) -> 19:24:17: the asleep tally of those 73 minutes was held in
memory and the 19:24 restart dropped it (5923217's `declined_since_last` is null).
FINDING: a pause can never act. `bid.rung_for` returns None for `pause_after_speech` (bid.py:139-140),
and the gate offers it only glance/emotion while the drained candidates are curiosity/agenda/mull, so all
five pauses decided 0.

## Wordless acts (query: `social.act` in window = 0; `gaze_policy` by policy/from/label)
0 acts of any rung: arrival glance 0, activity change 0, track start 0 (no music), look at a thing 0
(no `social.gaze_policy` row with a `label`; 59 rows are explore/orient/follow transitions), ambient 0,
pause 0, quiet_settled 0, noticed 0. Context only, after the window: 4 acts 19:37-19:45 (activity_change
x3, one `why=attention` glance 5925073) (`after_window_context.out`).

## Attention, pursuit, reach-out (`misc.out`, `thoughts.out`, `health_extract.json`)
Attention: 0 rows in the window (no thought wrote an attention effect; `drained_total.attention` 0 on every
occasion, last 5924036); peak none. Context: 19:35-19:42 it climbed to 17.66 (`subconscious.thought` 5926557).
Pursuit: 2 `curiosity.opportunity`, both arm `object`, route `search`, 19:32:27 after the named wake:
5923715 `desk`, 5923716 `glasses`; outcome the spike (the search route's effect); no look, no ask.
Reach-out: 0 used in the window; the day's budget reads used 2 of cap 3, last written 16:06:47
(`state.proactivity.reach_out`), hint false at the /health read (`bright` false).

## Subconscious thoughts (`thoughts.out`, `gateway_subconscious.out`, `brain_log_subconscious_window.txt`)
In the window: 0 `subconscious.thought` rows (last before: 5902729 16:31:18; first after: 5924379
19:35:34). Duplicates filed 0, `met` 0. Before the wake the pass returned quiet (1772 job fires, no Tier B
call: the window holds 3, all after 19:32:34); after it, the 3 Tier B calls (`model_gateway`, tag consumer=subconscious): 5923785 and 5923843
`CancelledError`, 5923944 `finish_reason: length` at 60 completion tokens -- none became a row.
The "9 since 460's publish" are post-window: at the 19:42 read all 27 rows since 16:34:43 were 19:35:34-19:42:01
(context, at the 19:48 read: notice 19, nothing 17, filed duplicate 11, filed stranger 2, connect 1).

## Lines the robot spoke that he did not prompt
None. 5 `tts_trace` in the window = 5 assistant turns, each answering his turn before it
(`after_window_context.out`: assistant turns whose previous seq is not `user` = 0; `mind.say` 0;
`social.act` 0). The five, verbatim, are in `turns.out` (22958-22966).

## Verdicts (window [18:34:30Z, 19:34:30Z))
| landing | verdict | the row |
|---|---|---|
| 445 intentions, matcher | NEVER HAD ITS OCCASION | 0 `armed`/`closed` rows, 0 `tool_call` in window |
| 447 forget/correct a fact | NEVER HAD ITS OCCASION | 0 `tool_call` in window |
| 448 30-day horizon | NEVER HAD ITS OCCASION | all 12 entering labels seen earlier the same day (`misc.out`) |
| 454 reach-out budget | HELD BY QUIET | `proactivity.reach_out` used 2/3, last write 16:06:47; none in window |
| 459 naps, quiet | FIRED | `body.rest` 5923558/5923810; `turn_null_run` 5923543 `rest:stir` |
| 452 wordless answers | HELD BY QUIET | 27 openings under `asleep` (5923556 `declined_since_last.asleep` 505); 0 `social.act` |
| 455 pause/ambient/quiet_settled | FIRED (pause only) | `social.opening` 5923769 `pause_after_speech`; decided 0 at all 5 |
| 453 gate parts, refusal reasons | FIRED | `social.initiate` 5923687 `refused {no_drive: 20}`, welcome drawn; 5923556 `why: quiet` |
| 457 subconscious | HELD BY QUIET | 0 thoughts; 3 post-wake calls cancelled/cut (5923785, 5923843, 5923944) |
| 449 pursuit | FIRED | `curiosity.opportunity` 5923715 (object, search, desk) |
| 458 attention to the gate | HELD BY QUIET | `drained_total.attention` 0 (5924036); 0 `noticed` openings |
| 450 interests | NEVER HAD ITS OCCASION | no nightly since landing; /health `interests` active 0, faculty `pending` |
| 451 goals from his life | NEVER HAD ITS OCCASION | no nightly since landing (last `goals.pass` 08:46:39Z) |
| 456 the night's note | NEVER HAD ITS OCCASION | no nightly since landing (last nightly rows 08:45Z) |
| 460 no repeats | HELD BY QUIET | 0 thoughts in window; its `duplicate` filing first seen 5925078 (19:37:23) |
| 461 ambient hears the room | NEVER HAD ITS OCCASION | 0 `ambient_gate` openings (mic muted to 19:32:06) |
| 463 a thought reaches the reply | NEVER HAD ITS OCCASION | `turn_request` 5923675..5924009: `noticed` null on all 6 (no fresh thought) |

Most important: (1) the hour he was present the robot was asleep and muted, so nine of the sixteen
were never tested with him; the read that tests them is an awake present hour. (2) A pause can never
produce an act (rung_for None + no wordless candidate). (3) Right after the wake the subconscious lost
all three calls (two cancelled while the robot spoke, one cut at 60 tokens).

## Part B (after the first nightly): pending
Interests with scores and sources; goals minted with citations and any step; the night note's text and
whether it was raised at his first visit; themes failing 450's half-the-content-words test.
