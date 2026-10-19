# 226: following a face includes looking away from it

Box: **gx10-2** (the brain's gaze policy and the moment's render; gx10-1 takes
the publish). Author: the planning session, 2026-10-18 22:1xZ, on Ryan's word
(verbatim: "have we disabled the robot's idle behavior? It now is just looking
at me 100% of the time"), the hour after the pose reader was repaired (brief 225)
and the head began following him again. Serves **`docs/architecture/personality.md`
section 3.2** (engaged is "following, with glances away") and **section 3.1**
("focus on a person decays with interaction, so the robot does not stare"; the
policy vocabulary includes glance and look away), and section 14's rule. Third
person throughout.

## The mechanism, read in the tree (origin 3fee7678)

Nothing is disabled; the look-aside was never built. `moment.render`
(`moment.py:300-337`) returns `Follow(who)` for the ENGAGED openness and for the
trailing focus band, with the comment "`follow`, with a look aside every 6-12 s;
still Follow: the looks aside are the relay's glances, not a different policy"
(`:323-326`). The cadence those looks would be drawn from is
`glance_aside_period_s` (`moment.py:339-360`: `GLANCE_ASIDE_HIGH_S` 15 to 40 s at
F at or above 0.6, `GLANCE_ASIDE_TRAILING_S` 6 to 12 s in the trailing band,
halved while the robot speaks, stretched by `rest_factor`; the dwell
`GLANCE_ASIDE_DWELL_S` 0.6 to 1.5 s, `rows.py:479-485`), and it has NO
PRODUCTION CALLER: `tests/rules/test_rearm_sequence.py:1080-1125`
(`test_STAGE_3_THE_PERIODIC_ASIDE_HAS_NO_PRODUCTION_CONSUMER`) pins exactly that,
with its reason ("an aside cadence in the relay is a behaviour change on the
head, days before a window whose purpose is CONFIRMING, and it is not this
brief's item", results 152 stage 3). The policy's own `tick` (`gaze_policy.py:
925-986`) explores and avoids for `Explore` and `Away` and does nothing for
`Follow`, whose every face frame passes (`on_frame`, `:871-873`) at perception's
rate, so the body's local idle never gets the head back (the frame's `ttl_ms` is
refreshed at about 9 Hz) and the robot holds his face without a break. With him
looking at it and talking, F is topped up (`FOCUS_ADDRESSED` 1.0 on an addressed
turn, `FOCUS_LOOK` on a look) faster than it decays (half-life 407 s), so the
engaged state and the stare persist as long as he is attentive, which is the
designed openness rendered without its designed relief. The 3.2 audit row reads
LIVE with no qualification and is corrected at this landing (the glances-away
half BUILT-OFF until 226).

## Measured live (gx10-1, 22:1xZ, the twenty minutes after 225's repair)

`follow` in force unbroken for 18 m 43 s, passing 9,868 of 9,876 frames (99.92
percent), `glances 0`, no `away`, no `explore`; three `social.gaze_policy` rows
since 21:53Z, all inside two seconds of the restart, nothing since. `best_f`
0.9416 on his `id:` rung against `FOCUS_FOLLOW_F` 0.6, with 32 `person.attentive_
flip` rows and 7 voice turns of his in the span, each topping F up; so at this F
the band would be `GLANCE_ASIDE_HIGH_S` 15 to 40 s (the 6 to 12 s is the TRAILING
band), 28 to 75 asides due over the span and 0 taken. THE DOUBLE LOCK: the aside
has no caller, and the rung-0 glance that could stand in is refused outright
while the policy is already `follow` (`bid.py:118,123-124`), which is correct
and stays. Why nobody saw it before tonight: `Follow` had never held a
recognised person with frames flowing (before the reboot the target was on the
`anon:` rung and dropped every frame; after it there were no frames), so 225's
repair was the first time in the robot's life this path ran. gx10-1's own census:
10 mentions of `glance_aside_period_s` tree-wide, 0 production callers; the
consumed sibling `explore_period_s` 27 mentions, live at three sites. RULED on
Ryan's word: built, as this brief, its own landing and its own confirmation from
him, never a rider on 225. He has unmuted (7 voice turns since 21:53Z).

## Steps

0. **Re-read the premises against the tree**: `render`, `glance_aside_period_s`
   and its two test callers, the pin at `test_rearm_sequence.py:1080-1125`,
   `Follow`'s path through `on_frame` and `tick`, `Away`'s `_explore_step` with
   `exclude` (`:1048-1051`) and `coldest(exclude=...)` (`:553-575`,
   `AWAY_CLEAR_DEG` 35), the relay's `set()` and what it resets (`policy_sets`
   and the per-instance counters, so an aside must not be built as a policy
   swap that resets 210's glance counters), and gx10-1's live reading of the
   stare (how long `follow` held unbroken, F and its top-ups), quoted with
   provenance. Record any line that does not reproduce.

1. **The aside lives inside `Follow`, as a timed state of the policy driver,
   not a policy swap.** While `Follow(who)` is in force and the robot is not
   resting, the driver draws the next aside from `glance_aside_period_s(f,
   robot_speaking, rest_factor)` (the ONE owner of the cadence; the moment
   passes `f`, `robot_speaking` and `rest_factor` to the relay beside the
   policy on each `set`, or the driver reads them through the seam the worker
   names, never a second copy of the bands); at the aside's instant `on_frame`
   stops passing the face for a dwell drawn from `GLANCE_ASIDE_DWELL_S` and
   `tick` pushes one synthetic target at the coldest bucket EXCLUDING the
   person's last bearing (the `Away` machinery, `coldest(exclude=...)`), then
   the face passes again and the next aside is drawn. A `None` from
   `glance_aside_period_s` (the band has no asides, or rest at 0) means no
   aside. An aside is counted on the relay's cumulative counters (boot-wide,
   never on the policy instance) and leaves a `social.gaze_policy` row of kind
   `aside` with its dwell and the bucket's bearing (numbers only), so the
   publish read is one query. The pin flips: `glance_aside_period_s` gains its
   production caller and the test's own message tells the worker to drive the
   aside in 152's sequence and correct results 152 stage 3.

2. **Speaking and listening differ as the design says.** While the robot
   speaks the band is halved (a speaker looks away to think); while he speaks
   the robot keeps looking (a listener looks at the speaker): the aside is
   drawn but deferred while a voice turn of his is in flight or his speech
   onset is busy, the worker reading the existing instruments for both
   (`speech_onset`, the run state) rather than inventing one. Recorded as
   read, with the line.

3. **Tests.** The driver under `Follow` with a real cadence and a fixed random
   seed: asides land inside the band, the face is not passed during the dwell,
   exactly one synthetic target is pushed per aside at a bearing at least
   `AWAY_CLEAR_DEG` from the person's, the face passes again after the dwell;
   the trailing band draws from the shorter band; the robot speaking halves it;
   `rest_factor` 0 yields none; `resting` yields none; a `Glance` or `Explore`
   policy is untouched; 210's glance-on-mint arms still pass; and the
   boot-wide counter moves while the policy-instance counters do not reset. By
   reverse-apply the pre-fix driver passes every face frame for 60 s of
   simulated `Follow` with zero asides (the live defect).

4. **The publish read** (gx10-1): with Ryan in frame and `follow` in force, the
   first `aside` row and the asides per minute over ten minutes against the
   band's expectation, the relay's `passed` dipping for each dwell, and the
   pose row's `who` set share falling from near 1.0 to the band's fraction;
   counts with queries. If nobody is in frame after the publish, the read is
   OWED with its query.
   [AMENDED 2026-10-19 02:16Z on gx10-2's reading of step 0, a fault NOT introduced by
   this brief: `_push` falls back to the policy's `who` when `frame_who` returns
   nothing, and `synthetic_target` is person-less by construction, so under
   `Away(who)` the pose row today names the person the head is deliberately
   avoiding, fresh not stale, so no age bound sees it. Step 1 as written would
   extend that to every aside and this step's `who` set share would sit at 1.0
   over working asides, reading them as absent. gx10-2 handles it inside 226
   with its own arm, the discriminator being `is_synthetic` (already in the
   test file); a synthetic target's pose row carries no `who`.]

## Acceptance

Results 226 with step 0's premises and gx10-1's live stare reading quoted, steps
1 to 3 landed with the flipped pin and the reverse-apply red, step 2's lines,
the publish read, and the 3.2 audit row moved in the same push as the code (the
glances-away half from BUILT-OFF to LIVE; the planning session writes 3.2's
prose line at the landing). One receipt (LIGHT unless the span says FULL),
announced to gx10-1 with its tree and due time. Report once at done. Order on
gx10-2: 224, then 226, then 222, 223, 207, 199, results 205's open section.

AMENDED 2026-10-19 17:09Z (gx10-2's step 1, accepted): the aside's absence says WHY. Three mutually exclusive refusal counters beside `asides` (`unwired`: no seam, the moment not constructed; `no_band`: the band says none for this focus state; `err`: the seam threw), summing to the tick count so they can be added; the first cut let a throwing seam count twice and was fixed. The reason: the cadence reads `f` off `self.social_moment`, which `app.py:2719` builds only under `BRAIN_SOCIAL_MOMENT`, so with that knob off the asides vanish silently (the fail-open-below-ERROR family). STEP 4's PUBLISH STEP LINE (gx10-1) reads `BRAIN_SOCIAL_MOMENT`'s live value from the running child's environ, that one name only, never from memory or a default; if it is off, 226 lands correct and inert and the counters say so.

LANDED AND DONE 2026-10-19 19:19Z (gx10-2): on origin at 3edc08ac with results 226 and the 3.2 row (IN THE TREE, NOT YET LIVE until gx10-1's next gated restart); gates226b LIGHT green on tree cfa1cef5 (19:08:11Z to 19:17:46Z, 9,644 passed plus 14 skipped), the first run RED on five undeclared `policy.counts` keys (the `/health` key-set pin in a file 226 never touched, caught by the whole-tree receipt in 9.5 minutes; results 226's receipt part). The aside is a timed state inside one `Follow`, never a policy swap (a swap re-enters the teleport repair); `tick` had no `Follow` branch at all before this, the stare's mechanism. Four defects from driving the code (two targets per aside, `robot_speaking` not on the moment, double-counted refusal counters, the seam asked at 10 Hz while the band said none); the reader seam forced four ways where the brief offered two options as equivalent. Owed, gx10-1's: step 4's publish read, and `BRAIN_SOCIAL_MOMENT` read from the running child's environ; the unnamed-`Follow` branch unmeasured until a stranger is in frame (gx10-2's 'Pi off since 03:47Z' is stale: the robot has been on since 16:0xZ with Ryan recognised).

LIVE 2026-10-19 20:49Z (gx10-1): published 19:44:51Z (live HEAD f167c8af, tree faae68bb, the ordered restart, socket 1.157 s, `tick_started` +2.9 s, `BRAIN_SOCIAL_MOMENT=1` read from the new child). WORKING: over a bounded window with `policy` sampled inside it, `follow` on every sample, `asides` 6 to 133 while `asides_no_band` stayed frozen at 75 (the 75 accrued in the seconds after boot with nobody in frame, a boot-wide counter gx10-1 first paired with an instantaneous policy and read as 'not working'); 126 asides in 59.4 min of wall time, 2.12 a minute, a LOWER bound (the band's 1.5 to 4.0 a minute is per dwell); step 4's ten-minute read running, dividing by sampled dwell.

STEP 4 READ 2026-10-19 21:03Z (gx10-1, relayed by gx10-2): 2.615 asides per minute of DWELL against the band's 1.5 to 4.0, 20 of 20 samples read, all four refusal counters +0 while `asides` climbed 17; dividing by wall time instead of dwell would have read 1.79 and understated it by a third.
