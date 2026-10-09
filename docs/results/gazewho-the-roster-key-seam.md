# FINDING AND FIX: a `Follow` could never match the frame it named

**Unnumbered deliberately**, for the reason
`docs/results/gaze-feed-runtime-directory-fault.md` gives: planning owns the
numbering. Written 2026-10-09 by the gx10-1 session, from a brief whose measured
mechanism was wrong in a way worth recording beside the fix.

Ryan, 2026-10-09: *"the robot is not tracking my face or looking at anything."*

## The fault, in one paragraph

The brain's gaze policy and perception's gaze frames **name people in two
different namespaces, and nothing converted between them**. A policy's `who` is
a ROSTER KEY: `social/moment.py:MomentTask.tick` takes `present` off
`state.social.scene`'s people, whose `who` is `id:<name>` by
`social/scene.py:scene_person`'s own docstring (*"`who` is the roster key as
`room_now` already carries it"*), and `render` (`moment.py:318-323`) passes it
straight into `Follow(who=who)`. A frame's identity is the CONTRACT's `label`,
the bare name: `body-protocol-v2.md` §4.10.1 says *"`label` is the identity or
null"* and its example carries `"label": "ryan"`. `gaze_policy.frame_who`
returned that bare label, so `on_frame`'s
`passes = policy.who is None or who == policy.who` (`gaze_policy.py:628`)
compared `'Ryan'` against `'id:Ryan'` and was **False for every frame**. The
head never moves and `/health` says `policy: follow`.

## Measured, both sides, in the same minute

| what | read at | value |
|---|---|---|
| the live gaze document's 16 frames | 2026-10-09 16:16:15Z | `label='Ryan'`, `track_id=6`, `ttl_ms=400`, all 16 `target` kind |
| `state.social.scene` people | 2026-10-09 16:17:27Z | `who = 'id:Ryan'`, `identity='named'`, 1 person |

`'Ryan' != 'id:Ryan'`. The inner frames are nested under each document entry's
`frame` key — a first read that printed `label: None` for all 16 was reading the
ENVELOPE's key set (`('frame','seq')`), which is why the key list is printed
before any value is asserted.

Commands, in the same calls as the sentences above:

```
python3 -I -c "...json.loads(Path('/tmp/.../gaze-snap.json'))... [e['frame'] for e in d['frames']]"
python3 -I -c "...sqlite3 ...hexapod.db?mode=ro... SELECT json_extract(json,'$.people') FROM state WHERE key='social.scene'"
```

The store is at `~/.local/share/hexapod/hexapod.db` (**share**, not state).

## Which side was wrong, and what the other would have cost

**The brain's matcher.** The contract DEFINES `label` on a 4.10 target frame and
defines it as the bare identity, so perception is contract-correct and emits
exactly what §4.10.1 specifies. Making perception emit a roster key would be a
**contract change** to §4.10.1, would break the body's own consumer
(`body/frames.py:_apply_gaze` puts `label` on `state.target.label`) and
`brain/body/v2.py:build_gaze_target`'s key-set parity test, and would put the
brain's key grammar (rules 5) onto perception's wire — the coupling the two
`row_keys` modules exist to avoid. Adding a NEW `who` field to 4.10 is also a
contract change, for a value the brain can derive from fields already on the
frame. The brain's `Follow(who)` cannot stop carrying `id:` either: `present`
comes from the scene's roster keys, and `moment.py:373`'s privacy rule is that
social rows carry roster keys and **no words**.

So: **brain-side only, no contract change.** `frame_who` now answers in
roster-key space.

## It is NOT the invented join this repo forbids

`moment.py:1388` warns that *"inventing `"id:" + slug` is the join this repo has
paid for twice"*. That warning is about a **slug**, which is a DIFFERENT STRING
from the label (`slug('Ryan Rondeau')` is `ryan-rondeau`). Here:

* `perception/people.py:315` — `self.identity = track.label`
* `perception/gaze.py:816` — `label=entity.identity`
* `perception/people.py:386-387` — `if track.status == STATUS_KNOWN and track.label: return f"id:{track.label}"`

One attribute, one expression. `id:` + the frame's label **is** the roster key by
construction in perception's own module, not a join across two namespaces.

## What was NOT fixed, and why it was not

A person perception has **not named** is `anon:<pid>` or `tr:<hex>` in the roster
(rules 5), and the frame carries neither. Its only other handle is the wire
`track_id`, an integer that `perception/gaze.py:_wire_track_id` derives from the
tracker's 6-hex id with **nothing that turns it back**, so `frame_who` answers
`track:<int>` and `Follow('anon:…')` still drops every frame. Pinned by
`test_an_unnamed_person_still_cannot_be_followed` so a later fix goes red
deliberately. It is **not** cured by letting an unmatched frame pass: that would
take away the only thing a targeted policy does, refuse the frames of the person
it is not about, and would silently defeat `Away` and `Glance`. It is the second
item, after this one; the live complaint is about a NAMED person, so this fix is
the one that answers it.

## The brief's own mechanism was wrong, and so is "it is live"

Recorded because the next reader will meet these claims again:

1. **"`perception/gaze.py` sets none of `label`, `track_id` or `who`; a grep for
   all three over that file returns nothing."** FALSE. `gaze.py:815-816` passes
   `track_id=self._wire_track_id(entity.track_id)` and `label=entity.identity`
   into `build_target`, whose frame dict carries both keys unconditionally.
   Measured against `origin/main` at cd84d01b: `grep -c label` over that file
   returns **5 lines**, `grep -c track_id` **17**, `grep -c who` **7** (the
   last are `whoever`/`whole` and not the field).
2. **"every gaze frame perception writes carries `who = None`."** FALSE on both
   halves: there is no `who` field on a 4.10 frame at all, and `frame_who`
   answered `'Ryan'`, not `None`.
3. **"my grep for 'who' over the contract returned NOTHING, so the field may not
   be in the contract."** The grep is right that `who` is not a 4.10 field; the
   conclusion drawn from it is wrong, because the field that carries identity is
   `label`, which §4.10.1 defines and §4.10.1's example shows.
4. **"`BRAIN_SOCIAL_MOMENT=1` and `BRAIN_GAZE_POLICY=1` are both on now, so this
   is live."** FALSE for the running process. Read from the brain child's own
   environ (pid 1991036, started 16:13:15Z): `BRAIN_GAZE_POLICY = 0`,
   `BRAIN_SOCIAL_MOMENT = 0`. With the policy knob off the boot policy is
   `FOLLOW_ANY` = `Follow(None)`, which passes everything — and `/health` at
   16:15:58Z read `policy: follow`, `counts {passed: 205, dropped: 0}`,
   `delivered: 205`, `policy_dropped: 0`, `last_push_age_s: 0.021`. **Frames
   were reaching the body at the moment the brief said nothing did.**
5. `faces.json` carried `faces: []` (0 faces) at 16:15:31Z, not `FACES = 1`.

The brief's **consequence** is right and is the thing that matters: the moment
`BRAIN_SOCIAL_MOMENT=1` and `BRAIN_GAZE_POLICY=1` are both on and the social
moment names a person, tracking becomes impossible. The brief's readings were
taken against the PREVIOUS brain process; a restart at 16:13:15Z reset the
counters and published the knobs as off.

## Why the whole suite was green through it

`tests/rules/test_social_gaze_policy.py`'s existing sequences take
`who = driver.last_face_who` and then follow THAT. The expectation runs through
the function under test, so the two namespaces **could not disagree** inside any
test in the file — the "expectation computed by the code under test" fault
(CLAUDE.md, task 130 s2.3), in a namespace rather than in arithmetic. Every test
added here spells the key as a literal in the space `social/scene.py` publishes
it and never asks the matcher what it thinks a frame is about.

## The readable instrument

`policy: follow` with `passed` frozen and `dropped` climbing is what "working"
looked like from the outside. The instrument is **`passed` against `dropped`
over a window**, in both polarities, never the policy name:
`test_the_readable_instrument_is_passed_against_dropped_over_a_window` asserts
the person the policy names moves `passed` and leaves `dropped` at zero, and
that a policy naming someone else does the reverse on the same frames. One
direction alone passes for a matcher that has stopped discriminating.

## The way it goes live

`frame_who` is in `brain/`, imported by the brain unit, which runs `uv run
brain` from the live working tree. **It needs a gated brain restart**, and it
changes nothing until both `BRAIN_SOCIAL_MOMENT=1` and `BRAIN_GAZE_POLICY=1` are
in the environment the restarted child reads — which they are not today
(measured above). With the knobs off this commit is inert, which is the honest
state: it removes the trap, it does not turn the feature on.

## ADDENDUM, 17:55Z: the landed CLAUDE.md correction repeats the false mechanism

While this receipt ran (17:00:57Z to 17:51:44Z) three docs commits landed, one of
them `ba95a0cf`, a CLAUDE.md entry correcting the earlier `gaze.json` diagnosis.
Its DIAGNOSIS agrees with this file — a named `Follow` discards a healthy feed,
`passed` frozen while `dropped` climbs, which from outside reads as
`policy: follow` — and two of its claims reproduce against the files:

* **`BRAIN_GAZE_POLICY=1` does the opposite of its name.** CONFIRMED:
  `boot_policy` is `return Explore() if enabled else FOLLOW_ANY`
  (`gaze_policy.py:304`), and the knob's own comment says so. OFF runs
  `Follow(None)`, which passes every face frame; ON installs `Explore` and waits
  for the social layer to name somebody. (Its citation `gaze_policy.py:114-117`
  is off by six: those lines are the `RestRead` block, the knob's comment is at
  `:120-122`.)
* **Mitigated 16:13:15Z with both knobs at 0.** CONFIRMED independently: the
  brain child (pid 1991036, started 16:13:15Z) reads `BRAIN_GAZE_POLICY=0` and
  `BRAIN_SOCIAL_MOMENT=0`, and at 16:29:20/26/32Z `cursor`, `pushed`,
  `delivered` and `passed` advanced in lockstep (+114 over 12 s) with `dropped`
  and `policy_dropped` flat at 0.

**But its MECHANISM is wrong, and it is the same wrong mechanism this task's
brief carried:** *"perception's `gaze.py` sets none of `label`, `track:<id>` or
`who`, so `frame_who()` returns None"*. `perception/gaze.py:815-816` passes
`track_id=self._wire_track_id(entity.track_id)` and `label=entity.identity` into
`build_target` on every target frame, and the LIVE document's 16 frames carried
`label='Ryan'`, `track_id=6` at 16:16:15Z. `frame_who()` returned **`'Ryan'`**,
not `None`.

**The difference is not cosmetic, because the two mechanisms imply different
fixes.** Under "perception writes no label" the repair is a PRODUCER change —
make perception label its frames — which is this task brief's candidate (a) and
is a **no-op**: perception already labels them, and every frame would still be
dropped, because the drop is `'Ryan' != 'id:Ryan'`. A session acting on the
landed entry would change perception, re-receipt, restart, and watch the head
still refuse to move. The fix has to be the conversion, and it has to be
brain-side.

The entry's `dropped` figure (8,429) and its dating of the fault to the first
named `Follow` at 2026-10-05T22:52Z are not re-derived here and are carried as
that session's readings, not as this file's.
