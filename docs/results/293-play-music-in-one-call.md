# Results 293: play music in one call, the way RRRobot did

Brief: `docs/tasks/293-play-music-in-one-call.md`. Box: **gx10-2** (code only;
gx10-1 publishes and reads the first play). Serves
`docs/architecture/personality.md` **section 9** (the hands: the Roon tools);
the audit row moved is named in part 8.

Written with 290 step 3 in one pass, as the brief allows ("merged into it, the
worker's call, one results file each"), because they are one surface: 290 step
3 is the walk's correctness and 293 is its shape. The walk fix is recorded in
`docs/results/290-the-search-finds-it-and-the-play-does-not-start.md`
section 4; everything about the one-call tool, the other tools' step back and
the prompt is here.

All times are this box's clock (`America/Vancouver`, printed in UTC where a
stamp appears); all code is cited by SYMBOL, never by a line number.

## 1. The premises, re-read against origin before anything was built

Origin was at `9e8080dbe` at the fetch; the branch `wt/281-names` rebased onto
it clean, and the coordinator's docs-only `bfeba902e` (results 292 section
8.2's pre-restart reading) sat on top. Everything below was read in this tree
at that point.

### 1.1 The brief's own account of how the parity was lost: CONFIRMED

Brief 215 named RRRobot's `roon_cli.py` surface, "play a QUERY to a named
zone" among it. Brief 221 replaced that with `roon_search` returning keys and
`roon_play` taking one. Both halves of the brief's story are visible in the
tree: `RoonAdapter.search` returns `{key, title, subtitle}` and nothing else,
`RoonAdapter.play_key` takes a key, and `STALE_KEY_REASON`'s comment block
names the lifetime that redesign created -- "until the next search in the same
zone, or until the brain restarts".

**The cost is measured and it is not an argument.** Results 290 section 1.5,
`ledger` id 3127492: `iterations: 8`, `max_iterations: 8`, `cap_hit: true`,
`final_no_tools: true`, `ms: 28537`, against a turn whose `total_ms` was
77,671. Nine spoken fragments, nothing played. Results 290 section 1.4: **0 of
10 `roon_play` rows all-time carry `ok: 1`.**

### 1.2 The level shape: TAKEN FROM THE RECORD, NOT DESIGNED

Results 290 section 2.7 is the only reading of this surface anyone has, and
every fixture in `tests/rules/test_roon_music_skill.py` is transcribed from
it. Three runs of gx10-1's `bench/290/gx10-1/probe_play_walk.py` against
Ryan's own core agree item for item; run 3 is a clean single run with 0
retries and every browse and load answered.

| level | under `Tracks` | under `Albums` |
| --- | --- | --- |
| search page | 6 items, 6 of 6 hint `list` | the same page |
| heading entered | 43 items, **43 of 43 hint `action_list`** | 43 items, **43 of 43 hint `list`** |
| first item entered | count 1, the item AGAIN, hint `action_list` | count 1, the item AGAIN, hint `list` |
| that entered | **4 items, 4 of 4 hint `action`**: `Play Now`, `Add Next`, `Queue`, `Start Radio` | **ABSENT -- the core was never asked** |

Two things in that table decided the build. The first is the **extra level**:
entering a search result returns the result again rather than its contents, so
a track's actions sit one deeper than any design read predicted. The second is
the **absence**, and it is the single most important fact in this task: the
probe's hard line stopped at the album's `list`, so what an album offers below
it is unmeasured. Not empty. Not zero. Unasked.

### 1.3 287's carve-out, read at its own source before it was worked around

`read_twice`'s docstring and
`tests/rules/test_roon_adapter_against_the_library.py`'s
`test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE` both say the same
thing: the action browse is not retried, and the pin is a SOURCE assertion
over `play_key`, not a count. Results 287 section 1.1 says why it cannot be
otherwise -- `roonapi`'s `_request` deletes its pending entry on the way out,
so a retry is necessarily a second REQUEST and never a longer wait.

**That pin is still green on this landing, unweakened**, and part 3 is the
whole account of how it coexists with a one-call play.

### 1.4 What this box could NOT read, stated before anything rests on it

- **There is no Roon core reachable from gx10-2.** Every arm here drives
  `GeneratedRoonApi`, generated from the installed `RoonApi` by
  `inspect.getmembers`, against pages transcribed from gx10-1's probe.
- **Nothing was played.** No call of any kind went to Ryan's core from this
  box. The one-call path is UNVERIFIED IN PRODUCTION and part 7 says exactly
  what the first live ask will settle.
- **The album's action level stays absent.** The probe is gx10-1's, the token
  is gx10-1's, and the one further descent results 290 section 2.10 asks for
  is not this box's to take. Part 4 is the design that makes the live robot
  capture it instead.

## 2. What was built, by symbol

All in `brain/src/brain/integrations/roon.py` unless named otherwise.

| symbol | what it is |
| --- | --- |
| `RoonAdapter.play_music` | search, descend and act in ONE call and one browse session |
| `RoonAdapter.walk_to_actions` | the descent, reads only, every one read twice |
| `fire_action` | the ONE request that is a play, module-level so a pin has a target |
| `RoonAdapter._fire` / `_check_latch` | the unconfirmed-play latch, per zone |
| `ActionMissingError` / `REASON_ACTION_MISSING` | the core answered and offered no such action |
| `PlayUnconfirmedError` / `REASON_PLAY_UNCONFIRMED` | an action was sent and never answered |
| `ACTION_CONFIRMED` / `ACTION_UNCONFIRMED` / `ACTION_STATES` | the two states of a fired action |
| `ACTION_TITLES_OBSERVED` | the four titles the core printed, as the tool's enum |
| `PLAY_DESCENT_MAX` | the descent bound, derived in part 5 |
| `ZONES_OBSERVED` / `VOLUME_DEFAULTS_OBSERVED` | his zones as measured; the volumes that were not |
| `RoonAdapter.browse_path` | gains `title_filter` and `start` (brief step 2) |
| `roon_play_music` | the eighth tool, declared FIRST |
| `prompts/TOOLS.md` `#### Music` | the procedure the model reads at boot |
| `brain/src/brain/turn/engine.py` `TOOL_CAP_SPENT` | the capped turn is told the budget is gone |

`roon_play_music(zone, query, type, action="Play Now")`. It answers
`{ok, zone, type, title, subtitle, action, action_state}` plus 287's four
`BrowseMarks` fields, or a refusal carrying a declared slug and the same four.

## 3. THE 287 TENSION, RESOLVED IN THE CODE RATHER THAN IN A SENTENCE

The planning session named this as the thing most likely to go wrong: 293
wants fewer round trips, 287 forbids re-issuing an action. They are not in
conflict once the two halves are separated, and the separation is mechanical.

**ONE TOOL CALL IS NOT ONE ROUND TRIP.** Collapsing four tool calls into one
does not reduce the number of library calls at all -- it is the same search,
the same browses, the same loads, in the same browse session. What it removes
is the model's turn between them, and with it the four chances for the turn to
end, the cap to be spent, or the key to go stale.

**SO 287 APPLIES INSIDE THE CALL, UNCHANGED, AND MORE STRONGLY.** Every READ
in `play_music` -- the search's two browses and two loads, each descent's
browse, each level's load -- goes through `read_twice`. The argument for
re-reading is *stronger* here than in the split shape: when a navigation
browse abandons its poll inside a one-call play, there is no tool call left to
re-issue it, so the whole call fails and the model must repeat the entire
walk. `test_EVERY_READ_IN_THE_ONE_CALL_IS_READ_TWICE_AND_THE_ACTION_IS_NOT`
drives a `None` into a descent browse and asserts the walk recovers, with
`marks.retries == 1` and the item browsed twice with no advance between.

**AND THE ACTION IS ONE REQUEST, IN ONE FUNCTION, PINNED.** `fire_action` is
module-level with a single `call(...)` in its body. `play_music`'s own body
contains no `browse_browse` at all; `walk_to_actions` returns the action items
and never enters one. The pins are in
`test_fire_action_IS_THE_ONLY_PLACE_AN_ACTION_IS_BROWSED_AND_IT_NEVER_RE_READS`,
and they parse the function and unparse its body rather than grepping its
source -- see part 9.2, which is a fault of 287's pin that this task hit.

### 3.1 THE FAILURE MODE THE COLLAPSE CREATES, AND IT IS REAL

The brief asked for this to be resolved explicitly rather than hoped past, and
there is a real one. It is not the one the tension suggested.

**`play_key` already had it and nobody had noticed.** Its last line was
`api.browse_browse({**opts, "item_key": first.get("item_key")})` followed by
`return True`. The action's answer was discarded, so `ok: true` meant "we sent
a browse", not "the core played". Results 290 section 1.5 has the robot saying
"Found them. Starting it." into a room where nothing started. **"The core
never got it" and "the core got it and played" were already one answer, and
they were both spelled `ok`.**

What the one-call shape adds is that the arguments are *idempotent-looking*.
A model handed `{zone, query, type}` and a refusal can simply call it again,
and under the two-tool shape the stale-key refusal would have stopped the
replay because the generation moved. Here nothing moves.

**THE DESIGN, IN THREE PARTS.**

1. **The action's answer is READ** (`fire_action`). A mapping is
   `ACTION_CONFIRMED`; a `None` -- the poll expired -- is
   `ACTION_UNCONFIRMED`. It is never re-read.
2. **`unconfirmed` is its own refusal, not an `ok` and not a `timeout`.**
   `REASON_PLAY_UNCONFIRMED`, and its message is written for the robot to
   relay: "it was sent and the core did not answer -- it may be playing
   already; check before sending it again." A `timeout` on a read costs
   nothing; this one may have started music, and a census that counts them
   together cannot see the difference.
3. **The zone latches.** `self._unconfirmed[zone]` is set, and the next
   `play_music` or `play_key` into that zone refuses BEFORE touching the core
   (`test_AN_UNCONFIRMED_PLAY_LATCHES_THE_ZONE_AND_A_READ_CLEARS_IT` asserts
   `api.calls == []` on the held call). `now_playing(zone)` clears it, and a
   confirmed action clears it.

**WHAT THE LATCH DOES NOT CLAIM.** It does not answer the question. The zone
subscription `now_playing` reads can lag the core, so a cleared latch is not a
verdict about whether music started. Its job is narrower and is the whole
point: **it makes a blind second play impossible**, and it routes the question
to the one instrument in the house that can settle it, which is Ryan's ears --
the refusal text asks him. An ambiguous play is worse than a slow one; an
ambiguous play the robot resolves by playing again is worse than both.

The latch is per ZONE (`test_THE_LATCH_IS_PER_ZONE_AND_DOES_NOT_SILENCE_THE_WHOLE_HOUSE`)
and is cleared by a confirmed play
(`test_A_CONFIRMED_PLAY_LEAVES_NO_LATCH_BEHIND`), because a latch that armed
on every play would refuse the second song of the evening.

### 3.2 And the stale-key case is not reachable from the one-call path

The key `search` issues never leaves `play_music`: nothing else can search
that zone between the search and the walk, so the generation the walk uses is
always current. `test_THE_STALE_KEY_CASE_IS_NOT_REACHABLE_FROM_THE_ONE_CALL_PATH`
drives two one-call plays in a row (both succeed) **and** carries the control
in the same arm -- search, search, `play_key` still raises `StaleKeyError` --
so the first half is evidence about the one-call path and not about the
refusal having quietly gone away.

## 4. THE ALBUM: THE WALK STOPS WHERE THE MEASUREMENT STOPS

This is Ryan's own case (results 290 section 2.8: his two keys were album
keys) and it is the part of the brief this box could not complete as written.

**The descent rule is the measured shape, not a depth.** At each level
`walk_to_actions` loads and asks:

- any item hints `action` -> those are the actions; choose by title, fire one.
- exactly one item, and it is either hint `action_list` or a REPEAT of the
  item just entered (same title, which is what results 290 section 2.7
  measured for both the album and the track) -> descend it. Browsing a `list`
  navigates; 2.10 calls that descent "a read, not a build".
- anything else -> `ActionMissingError`, naming **every title with its hint**.

So a track plays and an album refuses, legibly, with the page it stopped on in
the error string.

**THE REFUSAL IS THE INSTRUMENT, AND THAT IS THE DESIGN AND NOT AN EXCUSE.**
Results 290 section 2.10 asks for one more probe descent on gx10-1 to capture
the album's unread level. That descent is not this box's to take, and guessing
the level is worse than refusing it: if an album's next level is its TRACKS
(2.10's own point 3 says it may be), entering the first one and playing it
answers "play the album" with one song -- music nobody asked for, which is the
failure 221's whole refusal exists to prevent.
`test_A_LEVEL_THAT_IS_NOT_THE_MEASURED_REPEAT_IS_NEVER_ENTERED` drives exactly
that fixture and asserts the walk refuses rather than picking.

Instead, **the first album ask on the live robot writes the missing page into
its own `tool_call` row**, through the error string, with no probe run and no
further click from Ryan. `reason: action_missing` is its own slug precisely so
a census can find those rows: they are neither "the Roon layer broke" nor "his
library is empty", they are "a page nobody has read".

**What that leaves true, said plainly: today, `roon_play_music` with
`type="album"` still does not play an album.** It fails in one call instead of
nine, it says what it found and why it stopped, and it records the level that
would fix it. The planning session's next move on this is one line of brief to
gx10-1 (2.10's steps 1-3) or Ryan's own first album ask, whichever comes
first.

## 5. THE TWO NUMBERS, DERIVED FROM MEASUREMENTS

**`PLAY_DESCENT_MAX = 4`**, and it is arithmetic over the record rather than a
round guess:

- 2 descents reach a TRACK's actions from the search result (results 290
  section 2.7: the repeat, then the actions; measured three times);
- results 290 section 2.10 enumerates exactly two further levels an ALBUM may
  need, its points 1 ("level 3") and 2 ("level 4");
- nothing in the record says there are more.

2 + 2 = 4. It is a backstop against a core that repeats forever, not a working
limit: every measured shape finishes inside it, and a core that wants a fifth
gets `action_missing` with its page on the row.
`test_THE_DESCENT_IS_BOUNDED_AND_THE_BOUND_IS_DERIVED_FROM_THE_RECORD` drives
an endlessly-repeating core and asserts exactly `2 + PLAY_DESCENT_MAX`
browses, so the bound is proved to bound.

**The action titles are not a number but they are the same kind of claim.**
`ACTION_TITLES_OBSERVED` is `Play Now`, `Add Next`, `Queue`, `Start Radio`,
read off the core (2.7), and the tool's `action` enum is that tuple rather
than a second list. **Matched by TITLE and never by position**, although
`Play Now` was at index 0 in all three runs: a position that happens to be
right is the fault 221 took out of the zone pick.
`test_THE_ACTION_IS_CHOSEN_BY_TITLE_AND_NEVER_BY_POSITION` drives all four.

## 6. THE OTHER TOOLS STEP BACK (brief step 2), AND THE PROMPT (step 3)

`roon_play_music` is **declared first** in `build_transport`'s list, because
that list's order is the order the model reads and the churn 290 measured came
from a tool surface whose first music verb was a search. Each description now
says when its tool is the right one and three of them point at the one-call
play. `roon_search`'s says it is for "what do I have by X"; `roon_play`'s says
it is for "a result he has already been shown and picked".

**`roon_browse` gains `filter` and `start`.** The scan begins at `start` and
pages against the CORE's own `list.count`, exactly as `_find_on_level` does --
the bound comes from the data, never from a number chosen here -- and stops
when `limit` rows have matched. The answer gains `filter`, `start`, `scanned`
and `more`, because "3 matches" over a level of 3,000 reads as "that is all of
them" unless the answer says how far it looked: the same split 287 made
between the core's `count` and our `shown`, for a filtered read. Three arms,
including one asserting an unfiltered read still reports `more: false` when it
did reach the end.

### 6.1 The prompt, and the one thing in step 3 that could not be measured

`prompts/TOOLS.md` gains `#### Music` under Integrations: ask in one call,
name the zone, what each other tool is for, what to say for each refusal slug,
and "two calls, then tell him".

**His zone names are read from the tool's own answer, as the brief requires,
and the reading is in the record.** Results 290 section 1.6 quotes row 1028's
`roon_zones` answer from his core at 2026-10-26T05:58:28.715Z: `Office`
stopped, `Bedroom` paused, `Living Room` paused, `HD800` stopped. That is the
core speaking through the robot's own tool. It lives in `roon.ZONES_OBSERVED`
with its citation and the prompt quotes it;
`test_THE_PROMPTS_MUSIC_PROCEDURE_AGREES_WITH_THE_CODE` asserts the two agree,
so a prompt cannot drift into a second, older list. The prompt also says when
the list was read and sends the model to `roon_zones` if a name is refused --
and `resolve_zone` already refuses an unknown zone naming the live candidates,
so a renamed zone costs a legible refusal and never a wrong room.

**THE PER-ZONE VOLUME DEFAULTS ARE ABSENT AND NOTHING WAS INVENTED.** Brief
step 3 asks for them "read from the tool's own `roon_zones` answer", and they
are not in that answer and not anywhere else: `roon_volume` has **never been
called** (results 290 section 1.4's family census lists `roon_play` 10,
`roon_search` 29, `roon_zones` 10, `roon_now_playing` 1, `roon_transport` 1,
and no `roon_volume` row at all), and `VOLUME_CAP_DEFAULT` 70 is a ceiling we
chose, not a level he set. `VOLUME_DEFAULTS_OBSERVED` is `{}` with that
reasoning on it, the prompt carries the cap and tells the robot to ask rather
than guess, and an arm pins the empty dict so a later author has to make the
claim deliberately. **This half of step 3 is BLOCKED, not done**: the
discriminator is Ryan saying what he likes each room set to, or a reading
after he has used `roon_volume` once.

## 7. WHAT IS UNVERIFIED, AND WHAT THE FIRST LIVE ASK SETTLES

This box certifies CALL SHAPES against measured pages. It cannot certify that
music comes out of a speaker, and 0 of 10 `roon_play` rows all-time says why
that distinction matters here.

Owed to gx10-1's publish and Ryan's own first ask, in order:

1. **A track.** The `roon_play_music` row: `ok`, `title`, `action`,
   `action_state`, `ms`, `browse_state`. Then `roon_now_playing`. Then his
   word. **This would be the first `ok: 1` play row in the record.**
2. **An album.** The row's `reason` should be `action_missing` and its error
   string should carry the album's unread level, titles and hints -- which is
   results 290 section 2.10's measurement, taken by the robot.
3. **The cap notice.** A turn that spends its calls should no longer end on a
   promise. The read is the reply text beside `cap_hit: true`.
4. **Nothing played from a bench.** No `roon_*` call from any harness; the
   robot's live session is Ryan's conversation.

### 7.1 THE READ ABOVE CANNOT BE TAKEN UNTIL gx10-1 RESTARTS, AND THAT IS NOT
THIS LANDING'S TO ARRANGE

Stated explicitly because a reader of part 7 would otherwise plan a read that
cannot produce an answer. As of 2026-10-29 02:4xZ, relayed from gx10-1:
**neither 292's client-leak fix nor 288 is in force on that box.** Both are on
origin, the live tree is fast-forwarded and clean, and all five changed
`brain/src` modules -- `roon.py` among them -- carry a `.pyc` older than their
source; the quiet gate returned exit 1 and `systemctl --user restart brain` is
refused there as a production deploy, which is Ryan's command and nobody
else's. The storm is still running at about 1,400 reconnect lines a minute.

**Nothing in this landing depends on that fix being live.** The one-call walk,
the four checked sites, the latch and the prompt are all independent of how
many clients the brain holds; results 292's own section 3.4 already pinned
that a search inside a storm reports `timeout` and not `library`, and the
walk's reads are the same `read_twice` either way.

**But the READING owed in part 7 does depend on it.** While the storm runs,
every Roon call in that process fails before it reaches a browse, so Ryan's
first `roon_play_music` ask would answer `timeout` whatever this landing did,
and would say nothing about the walk. So the order is: the brain restart that
publishes 292, 288 and this landing together -- which is **not a no-op and is
Ryan's to take** -- and only then the four reads. A `timeout` row taken before
that restart is a reading about the socket and must not be filed as one about
the play.

## 8. `docs/architecture/personality.md`

Section 9's **Roon play** row is MOVED (the row's status stays `LIVE` for what
is live; the clause appended names this landing as IN THE TREE, NOT YET LIVE,
and gx10-1's publish is the read it is owed). The clause names the one-call
tool, the measured level shape, the album's absent level, the latch, and the
four fault sites `library` was wearing. The audit's `Dated` line is
2026-10-29, which is this landing's date. No other row changed: nothing here
touches the mind, the social layer, perception's outputs or the body's
expression, and the console is untouched.

## 9. The instruments, and my own faults

### 9.1 The instruments were seen to fail

- **The album arm is driven on a core that answers an empty page AND on one
  that answers a track list** -- two shapes, two refusals, and the second is
  the one that would have played the wrong thing.
- **The three `timeout` arms carry a positive control.**
  `test_AN_ANSWERED_EMPTY_LEVEL_AT_play_key_IS_STILL_NOT_A_TIMEOUT` drives an
  answered empty page through the same code and gets `no_results`, so the
  arms above it are testing the `answered` flag and not "anything empty is a
  timeout".
- **The pre-fix behaviour is driven, not described.**
  `test_THE_INSTRUMENT_IS_SEEN_TO_FAIL_THE_OLD_WAY_FIRST` calls `_load_page`
  with a silent core, shows `([], False)`, and shows that the old `[0]`
  expression yields `[]` -- which is exactly what every caller downstream saw.
- **The cap-notice control is the half that could go wrong quietly.**
  `test_THE_NOTICE_IS_ABSENT_FROM_EVERY_REQUEST_THAT_STILL_HAS_TOOLS` asserts
  no request carrying tools carries the notice, on a capped turn AND on a turn
  that stops of its own accord. A notice appended one lap early would tell a
  model with calls left that it had none.
- **The descent bound is proved to bound** rather than asserted as a constant.
- **The source pins are seen to pass and to discriminate**: the same helper
  reports `read_twice` present in `walk_to_actions` and absent from
  `fire_action` and `play_key`, so a pin that matched nothing would show.

### 9.2 A fault of 287's pin, which I hit and then fixed in my own arms

`test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE` greps
`inspect.getsource(play_key)` for the string `read_twice`. My first draft of
`play_key`'s docstring EXPLAINED why the re-reader is kept out of it, and the
pin went red on the explanation. I reworded the docstring rather than touching
287's arm -- the pin is theirs and it never under-detects -- but the shape is
worth naming: **a source assertion that reads the prose is not reading the
code**, and its failure mode is a false red whose cheapest fix is deleting the
explanation. My own pins (`code_of` in
`tests/rules/test_roon_music_skill.py`) parse the function and unparse its
body, so they answer "does this code call it" and nothing else. 287's arm is
left as it is; replacing it is a one-line change for whoever next touches that
file, and it is recorded here rather than done inside another task's pin.

### 9.3 Faults and doubts of my own

- **I nearly wrote the album descent.** Results 290 section 2.8 says in so
  many words "what is missing is ... one more descent for the album shape",
  and it is tempting to read that as an instruction. It is not: the same
  section's next sentence says the level is absent, and 2.10 point 3 names a
  shape where a further descent plays the wrong thing. I stopped at the
  measurement. It means the brief's headline case still does not play, and
  part 4 says so rather than burying it.
- **The latch is new machinery for a state nobody has observed.** No
  `roon_play` row in the record is an unconfirmed action -- they are all
  earlier failures -- so `play_unconfirmed` has a base rate of zero
  OBSERVATIONS and not a base rate of zero EVENTS: the state was unreportable
  before `fire_action` read the answer, so nothing could have seen it. That is
  an instrument arriving, and the honest filing is that its first count is
  meaningless until a window exists in which it could have been non-zero.
- **The prompt's zone list has a staleness I cannot close from here.** It is
  dated in the text, pinned to a constant, and backed by `resolve_zone`'s
  refusal, which is as far as a box with no core can take it.
- **`now_playing` as the latch's clearer is a judgement.** It reads a
  subscription cache, so it can be stale; I used it because it is the only
  read on this surface that costs no browse, and because its job is to force
  a look, not to grade one. Part 3.1 says so in the code's own comment too.
- **The `user` role for the cap notice is a choice with a cost.** It lands
  after `tool` messages, which every chat template on this box handles, but it
  is a turn the model may echo. The alternative -- a system directive -- is
  102's path and is per-session, not per-turn. Recorded as a choice; the read
  is the first capped turn's reply text.

## 10. The receipt

Recorded in `docs/results/290-...` section 4.6 together with 290 step 3's,
because the two landed in one commit on one tree.
