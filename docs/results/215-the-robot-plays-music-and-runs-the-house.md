# Results 215: the robot plays music and runs the house

Box: gx10-2 (the Roon transport); gx10-1 (step 0, the house; the publish and
the pairing). Brief:
`docs/tasks/215-the-robot-plays-music-and-runs-the-house.md`.
**Serves `docs/architecture/personality.md` section 9** (the tools the robot
is offered, and the integrations they sit behind). Written 2026-10-17.

Ryan, 2026-10-17 05:17Z, asked why the robot cannot control Home Assistant or
play music. The house half was two credential lines and is gx10-1's step 0,
live since the 05:55:08Z restart. This file is the music half.

---

## 1. Step 1: the census, and a reader with no writer

Every reader of `roon.py`'s surface, by import rather than by grep:

| reader | what it takes |
|---|---|
| `brain/mind_loop/briefing_music.py:68` | the module; `RoonNowPlaying`, `NOW_TIMEOUT_S`, `NAME`, `ZONE_DEFAULT`, `MUSIC_ZONE_KEY` |
| `tests/rules/test_integrations.py` | the probe, the family, the health surface and the `KEYS` set |
| `tests/rules/test_integrations_briefing_music.py` | the scrobbler over a stub source |
| `tests/rules/test_tool_loop.py` | `roon_status` as a registered tool |

The shape `briefing_music` expects from a now-playing reading is
`{state, title, artist, album, zone}` or `None`, unwrapped by
`RoonNowPlaying.__call__` into `{ok, reason, track}`. The adapter returns
exactly that shape, which is why `briefing_music` is untouched — step 1's
own prediction, confirmed.

**AND THE CENSUS FOUND A READER WITH NO WRITER.** `briefing_music.py:129`
reads `getattr(mind, "roon_now_playing", None)` and **nothing in any package
ever set it** (one reader, zero writers, by grep over `brain/`, `mind/`,
`perception/` and `body/`). So `stub_now_playing` was not the documented
default it describes itself as — it was the ONLY path, and "retiring the
stub" (step 4) meant CREATING the writer rather than swapping a value. Found
by following the call out of the scrobbler, not by reading the docstring that
describes the seam, which is the rule this repo states for exactly this.

---

## 2. The decision the brief did not anticipate: where the token lives

Brief 215 step 3: the token "lives in its own 600 file under
`~/.config/hexapod/` (the worker names the path)". **It does not, and this
file names no location at all.**

On gx10-1 a write under `~/.config/hexapod/` is refused by that box's own
permission settings as a secret-store write, and `tools/roon_pair.py` is a
script this box hands that box to run. gx10-1 raised it before I built, and
proposed writing instead to `~/.local/state/hexapod/`, which it can write —
then withdrew the proposal in its own words: *"I offered a directory because
it sits outside the secret-store guard and called it 'the route I would pick
on the merits' — and the merits I was weighing were convenience, not
intent."*

That is the right reading and it is recorded here because the exchange is the
finding. **A guard on secret-store writes exists so a HUMAN decides where
secrets land; picking a path that clears its letter while defeating its
purpose is guard shopping**, and it is no better when a worker proposes it
than when a peer asks for it. Every laundering rule in this repo is about a
peer asking for something refused; this was a box proposing a route around
its own user's setting, unprompted, to the peer who would have had to build
it. Neither of us built it.

**The resolution: `--token-file` is a REQUIRED argument with no default**, so
the script bakes in no secret location and the operator's own permission
system decides at the point of use. The brain reads the path from
`ROON_TOKEN_FILE` in `integrations.env`, which Ryan already maintains.

**Hand-placing the token was the other route and is worse on its own merits**,
independently of any record: the token is MINTED by the pairing flow, so for
a human to place it the script must PRINT it, which puts a live credential in
a terminal transcript. That is 2026-09-20's key rotation in a new costume.
RYAN-DECISIONS 89 also carries "the token is granted by the Enable click and
saved by the pairing script, never typed" — though that sentence is the
planning session's recorded ANSWER to Ryan and not his ruling (gx10-1's
precision), so it is a reason to keep faith with what he was told rather than
a ruling in itself. The minting argument stands alone.

---

## 3. What was built

**The transport family** (step 2), six tools, every schema CLOSED with
`additionalProperties: false` — T6's rule, asserted over every tool rather
than spot-checked so a seventh cannot arrive open:

| tool | shape | read-only |
|---|---|---|
| `roon_zones` | no arguments | yes |
| `roon_now_playing` | `zone` | yes |
| `roon_search` | `query`, `type` enum, `limit` ≤ 20 | yes |
| `roon_play` | `zone`, `query`, `type` enum — Play Now only | no |
| `roon_transport` | `zone`, `action` enum of 5 | no |
| `roon_volume` | `zone`, `percent` 0..cap | no |

The enums are DATA (`TRANSPORT_ACTIONS`, `SEARCH_TYPES`) read by both the
schema and the executor, so the two cannot drift.

**Zones resolve by name**: exact first, then substring, **ambiguity refused
with the candidates named**. Choosing silently is how a request for "the
office" starts music in the bedroom, and the model can ask again with a
longer name in one turn.

**`ROON_VOLUME_CAP`, default 70.** `roon_volume` takes an ABSOLUTE percent,
so a misread request can put a zone to full in one call and the robot shares
a house. 70 is the highest value still unmistakably "loud music" rather than
"an emergency", so the cap never obstructs a normal request and does bound
the bad one. **Over the cap is a REFUSAL and not a clamp**: a clamp would
answer "done" to a request it did not carry out, leaving the model unable to
tell a loud room from a capped one. There is no relative form in this slice,
so no sequence of small steps walks past it. A bad cap value **fails SHUT** to
the default — a knob whose typo opens the guard is the `_flag` denylist fault.

**One adapter, `RoonAdapter`**, is the only thing that touches `roonapi`.
Every test fakes the adapter; a test that faked the library would be
asserting our idea of someone else's package.

**`unpaired` is a third status** (step 3) beside reachable and unreachable,
because "the core answers and the extension is not enabled" is neither, and
it read as a fault when it had to be one of the two. Unpaired offers
`roon_status` alone and the self-block line says what is wanted.

**The paired state is read LATE, not at startup** — both for the family and
for the scrobbler's source. The token file appears while the brain is already
running (gx10-1 runs the script, Ryan clicks Enable), so a state decided once
at boot would leave the robot mute until the next restart for a click that
had already happened. The family builder reads the token on every probe and
the scrobbler's source reads it on every call, so the transport arrives on
the first probe after the click with no restart.

**`roonapi` is declared in `brain/pyproject.toml` with the lock regenerated in
the same commit.** It brings **seven new packages** into the brain:
`roonapi`, `requests`, `urllib3`, `websocket-client`, `charset-normalizer`,
`ifaddr`, `six` (109 lines of `uv.lock`). Recorded as a figure rather than
left implicit: `requests` and `urllib3` are new to a brain that already has
`httpx`, and that is a supply-chain fact somebody should know before the
next dependency question.

---

## 4. `tools/roon_pair.py`, and its dry run

Run by gx10-1. **It attempts no write under `~/.config/` — not to
`integrations.env`, not to a new file there, nowhere beneath it.** The
evidence gx10-1 asked for, as evidence rather than as a promise:

```
$ python3 tools/roon_pair.py --core 192.168.88.9:9330 \
      --token-file <scratch>/would-be-token --dry-run
roon_pair: core 192.168.88.9:9330
roon_pair: token file <scratch>/would-be-token
roon_pair: extension 'Hexapod' (ca.ctrlaltdelight.hexapod)
roon_pair: DRY RUN -- would connect to 192.168.88.9:9330, wait up to 180s for
           the Enable click, then write the token to <scratch>/would-be-token
           with mode 600. Nothing was written.
roon_pair: writes exactly one path, <scratch>/would-be-token; no other file is touched
exit 0                      # and the path does not exist afterwards

argparse, by AST:   --core        required=True  default=NONE
                    --token-file  required=True  default=NONE
                    --wait-seconds              default=DEFAULT_WAIT_S
                    --dry-run                   default=NONE
`.config` in the file: 2 lines, both inside the module docstring (the prose
                       explaining why no location is named)
```

**The token is never printed** — not on success, not in an error, not under
`--dry-run`. The outputs are a path, a state word and a count of seconds.
**Waiting is said out loud**: a silent block is indistinguishable from a hang,
which is the fail-open-below-ERROR family at a human seam, and also from the
nine-day waiter.

The dry run returns BEFORE the `roonapi` import, so it runs on a box without
the library — which is how it ran here, since gx10-2 has no Roon core to pair
with. Exit codes: 0 paired or a clean dry run, 1 not paired, 2 usage, 3
library absent.

A refused write prints **the path and the errno, never the token**, because
that is exactly the case gx10-1's permission settings produce and the
operator needs to know which path was refused in order to choose another.

---

## 5. The arms

`tests/rules/test_roon_transport.py`, 20 arms: every tool's happy path and
its refusals (unknown zone, ambiguous zone, over the cap, unknown action, a
core that drops the call); the closed-schema sweep; unpaired offering
`roon_status` alone; the unpaired→paired transition for both the family and
the scrobbler's source; the 0600 write with its mode read back; the cap
failing shut; the privacy pin; and the pairing script's argparse by AST.

**Red first.** The new file cannot COLLECT on the pre-215 tree
(`AttributeError: module 'brain.integrations.roon' has no attribute
'VOLUME_CAP_DEFAULT'`), which is honest but is the weakest kind of red — it
says the names are new, not that the behaviour changed. **The discriminating
red-first evidence is three EXISTING pins in `tests/rules/test_integrations.py`
going red on the change**, each for the right reason:

- `test_roon_probe_is_a_tcp_connect_and_the_family_is_status_only` — `"not
  built yet" in note` failed, because transport IS built now and the status
  tool had to stop saying otherwise. A status tool that went on saying it
  would be the stale-claim fault in the robot's own mouth.
- `test_the_credentials_file_is_not_on_this_box_and_that_is_not_fatal` and
  `test_health_reports_every_integration_and_no_secret` — the `KEYS` set grew
  by `ROON_TOKEN_FILE` and `ROON_VOLUME_CAP`, and both pin it by EQUALITY. The
  equality is kept rather than loosened: a key arriving is what a reader of
  `describe()` needs to see.

Both source files were restored byte-identical by sha256 after the
reverse-apply.

### 5a. An arm caught a wording weakness, not a bug

`assert "Enable" in note` went red on a note reading *"Enabling it is a
click"* — `"Enable"` is not a substring of `"Enabling"`. The arm was right
for a better reason than it was written for: Ryan clicks a button **labelled
Enable**, and the note should name the literal label rather than a
conjugation of it. The note now reads "It is one click: Roon, Settings,
Extensions, Enable."

A second arm went red on its own correct input: the `.config`-outside-the-
docstring check compared each string constant against `ast.get_docstring`,
which cleans indentation and strips the trailing newline, so the module
docstring never equalled itself. It identifies the docstring by POSITION now.

---

## 5b. The token's parent, and a guard that created what it refused

gx10-1 chose the token's path and caught the weakness in the writer in the
same message: `write_token` asserted the FILE's mode and not its PARENT's,
which is "an assertion about the weaker half". The path, theirs:

    ROON_TOKEN_FILE=/home/ryan/.local/state/hexapod/roon/token

**The mechanism is real**: `unlink` needs write on the DIRECTORY, not on the
file, so a mode-600 token in a group-writable directory can be removed and
replaced by someone who cannot read it, and the brain would then load an
attacker's token from a file whose own mode looks perfect.

**AND THE EXPOSURE IS MASKED ON BOTH BOXES TODAY, which the first version of
this finding overstated.** I measured `~/.local/state/hexapod` at 775 and
never looked at what encloses it; gx10-1 did. On each box:

```
700 ryan:ryan  ~/.local/state          <- the traversal gate
775 ryan:ryan  ~/.local/state/hexapod
getent group ryan -> ryan:x:1000:      (no members but the owner)
```

Nothing but the owner can traverse to that directory whatever its own mode
says, and the owning group has one member. So the mechanism has no actor
here. A risk claim carries its denominator the way a count does, and the
honest statement is that this closes a hazard the enclosing permissions
currently **mask**.

**It is kept for the reason that survives that and is strengthened by it**:
the masking is a property of these two boxes today that neither the writer
nor its test can see, and it changes without anyone noticing — a
`~/.local/state` that became 755, a second member in the group, or this code
running anywhere else. A writer that asserts its parent is the only thing
that would notice. The writer now creates its parent 0700 and refuses a
group- or world-writable one, in both `roon.write_token` and the script's
`save_token`, held to the same shape by an arm.

### The guard's first version created the hazard it refused

Driving the script by hand — not the unit arm — found that the parent check
ran **after** the write:

```
refused: <dir> is mode 775: a token there could be unlinked and replaced ...
files in the loose dir: ['token']
```

The refusal was honest and the credential was already on disk in the
directory the refusal was about: a post-condition that detects the hazard by
creating it. **The unit arm could not see it because it asserted the raise
and stopped there.** The check moved before the open (a second copy stays
after, which notices a parent loosened between the check and the write), and
the arm now asserts the directory is EMPTY after the refusal — the half that
would have caught it.

Re-driven: refused, and `files in the loose dir: []`.

**The rule, in gx10-1's wording, which generalises further than mine did:**
for any guard that refuses an action, the arm asserts BOTH that it raised
AND that the thing it refused did not happen. "It raised" is a fact about
control flow; "nothing was written" is the fact the guard exists for. **And
a post-condition is only a guard when the effect is reversible — otherwise
it is a detector wearing a guard's name.**

It is the same shape as section 8a of results 216 from the other side: there
a caveat was right about its mechanism and unresolved about its subject;
here a guard was right about its hazard and wrong about its moment. In both,
being right about the hard part is what stopped anyone looking at the easy
part.

**And the enclosing-permission layout is identical on both boxes**, which is
a stronger reason for the fix than either of us first had: the masking
TRAVELS, so the exposure is latent everywhere rather than absent here.

---

## 5c. The third link: the core address must not reach argv either

gx10-1, before running anything: **`--core` required on argv was wrong for
the opposite reason `--token-file` required is right**, and it could not
have supplied the value anyway.

- **It cannot read `ROON_CORE`.** That lives in `integrations.env`, which it
  never reads, and the `integration.roon` state row carries no address field
  its own redaction would pass.
- **And argv is the wrong place regardless.** `/proc/<pid>/cmdline` is
  world-readable; `ps -eo args` showed it 487 processes' arguments at the
  time. A LAN core address is a private URL by this repo's rule, and
  `--core <host:port>` would hold it in the process table for the whole
  180 s of the wait.

**The asymmetry is the finding, and it is why the two arguments want
opposite treatments.** The token path is a DESTINATION whose choice belongs
at the point of use, so a default there would be this tree deciding where a
secret lands — which is what section 2 declined. The core address is an
INPUT that already has one canonical home the brain reads, and requiring it
on argv moves a private value OUT of a 600 file and into a world-readable
one. Required-with-no-default was right for the first and wrong for the
second, and "both are arguments" is the surface similarity that hid it.

So `--core` now defaults to `ROON_CORE` read through `load_integration_env`
— the tracked parser the brain already uses, which reads the file without
printing it and warns on a bad mode, rather than a retyped five-line reader
— and `--core` stays as an explicit OVERRIDE for a box with no env file. The
invocation gx10-1 runs is:

    tools/roon_pair.py --token-file /home/ryan/.local/state/hexapod/roon/token

**And the host is redacted in every line of output**, because the script's
output lands in whichever transcript ran it. The port and the token's path
print in full: a diagnosis needs both and neither is private. Driven:

```
roon_pair: core from --core, host redacted (12 chars), port 9330
...
grep -c '192.168.88.9' over stdout+stderr -> 0
```

(The address in this file's earlier dry run was a fixture of mine, not
Ryan's core. gx10-1 flagged it without assuming either way, which is the
right handling of a value that might be private.)

### The chain went one link further three times

The token's write, then the pointer's write, then the input's transport.
**Each time the thing just fixed was right and the next link had the same
property**, and each time we stopped at the link we had been looking at.
gx10-1's reading is the one to keep: this is not carelessness but a shape,
and the remedy is to ask *"and what else does this value have to pass
through"* once more than feels necessary. A secret's resting place, the
pointer to it, and the address it is fetched from are three different values
with one rule between them.

---

## 6. The audit row

**The section 9 Roon row moved** (NOT BUILT → BUILT-OFF, the transport in the
tree and gated on a pairing that has not happened), and section 14's `Dated`
line was re-dated in the same push.

---

## 7. Receipt and publish

Brain code and one new dependency, no `perception/` path, so **LIGHT**;
announced per run to gx10-1 with its tree and due time.

**gates215b is the receipt that certifies what landed**: LIGHT, 9,167 passed, `sum-of-exits 0 over 2 gates`, `foreign=0` at every census, reconciling as 9,165 + 2 arms. **gates215 was GREEN on the pre-change tree** (LIGHT, 9,165 passed,
`sum-of-exits 0`, reconciling as 9,145 + 20 new arms) and is SUPERSEDED by
section 5b's change; `gates215b` certifies what landed. The green is kept as
a real reading of the other ten paths in the span, and the receipt was let
close rather than killed three-quarters through, which is how a void gets
manufactured.

**This is the one pull where the four `.pth` sha256s may legitimately move**,
because the span adds a dependency. gx10-1's control reading, taken across
both of today's earlier pulls when they did NOT move: `ecf7a632328ca39b`
body, `74a52cf07e20ad19` brain, `30109e33ee9b1501` mind, `52d413a589a5e3b7`
perception.

gx10-1's sequence after the pull: `uv sync`, gated restart, step line reads
`state.integration.roon` and the family list (expect `roon_status` alone —
unpaired); then `tools/roon_pair.py` with a token path of its own choosing;
it prints the waiting line; gx10-1 tells the planning session the extension
is waiting; **Ryan clicks Enable** (RYAN-DECISIONS 89's second half); the
script saves the token; `ROON_TOKEN_FILE` goes in `integrations.env` and the
brain picks the transport up on its next probe — no second restart needed,
which is what the late binding is for.

If every path gx10-1 can write is refused by its settings, that is an
addendum to RYAN-DECISIONS 89 for Ryan and **not a workaround either box
builds**.

## 8. Step 6's step line, read at 2026-10-17T16:1x-16:3xZ

The publish landed at 14:10Z. What follows is the step line the brief asked
for, with the half that cannot be read yet named as an absence and not left
blank.

**The dependency is in the live environment**: `roonapi` **0.1.6** at
`.venv/lib/python3.12/site-packages/roonapi`, declared at
`brain/pyproject.toml:32` as `roonapi>=0.1.6`.

**THE FOUR `.pth` SHA256 PREFIXES DID NOT MOVE**, though section 7 said this is
the one pull where they legitimately may: `ecf7a632328ca39b` body,
`74a52cf07e20ad19` brain, `30109e33ee9b1501` mind, `52d413a589a5e3b7`
perception — identical to the control. The anticipation was sound and the
mechanism says it could not have happened: a `.pth` encodes the editable path
mapping for *our four packages*, and a third-party wheel adds a directory to
`site-packages` without touching any of them. So the control reading survives
as a control, and `uv sync` adding a dependency is not an event that can move
those four hashes.

**The family list, live**: 14 tools in 8 families —
`briefing, camera, deep_think, enrolment, home_assistant, memory, rest, web`.
The **house half of 215 is LIVE**: `ha_call_service`, `ha_get_state`,
`ha_list_areas`, `ha_list_entities` are all offered, with
`state.integration.home_assistant` reachable since 14:10:11.985Z.
**The music half offers nothing at all**: `roon.py:650-668` declares six tools
(`roon_zones`, `roon_now_playing`, `roon_search`, `roon_play`,
`roon_transport`, `roon_volume`) and **zero are in the live names list**.

**That is correct, and the brief's own step line predicted something that
cannot happen.** `roon.py:395-396` states the shipped rule — "an unpaired or
unreachable core registers no family at all" — which agrees with the brief's
section 3 ("the family is registered only when reachable AND paired") and
contradicts section 7's parenthetical, "expect `roon_status` alone — unpaired".
Those two sentences in one brief cannot both be true, and the code implements
the first. There is no `roon_status` tool in the tree at all. **The expectation
in a step line is as citable as a claim** and this one would have had the next
reader hunting for a withheld tool that was never built.

**`state.integration.roon`**, read live rather than from the row's stamp:
`reachable False`, `detail "<core>:9330 is unreachable"`, `last_error
"OSError: [Errno 113] Connect call failed"`, `since 2026-10-17T14:10:15.304Z`.
The counters are the liveness and the row is not: `/health.integrations.roon`
reads **probes 17, failures 17, next_probe_s 600.0**. `base.py:35-40` writes
that state row **only when the state CHANGES**, so `since` is the transition
instant — a two-hour-old stamp there is an unchanged state, not a stopped
probe, and reading it as staleness would have been the edge-driven-writer
fault. The probe is alive and the core is not.

**THE SCROBBLER'S ARRIVAL ROW: 0 rows all time.** An absence with a
denominator *and* a cause:

- `ledger` rows with `$.event = "scrobble"`: **0**, all time.
- The job is demonstrably firing: `state.mind.music.last_check` at
  **2026-10-17T09:10:00-07:00** (16:10:00Z), on `briefing_music.py:78`'s
  `*/10 6-23` in the robot's zone, every fire returning
  `{status: skipped, reason: unreachable}` with the core's own sentence.
- The **3** `scrobble_skipped` ledger rows all time are **NOT a sample count**:
  `briefing_music.py:162` writes one only when the *reason changes*
  (`if str(before.get("reason") or "") != reason`). The sample count lives in
  the state row and the in-process counters. A reader who divides 3 by the
  fire grid concludes the job is dead.
- `state.mind.music.day.date` reads `2026-10-16` while the robot's local date
  is the 17th, and that is **correct, not a task-211 instance**: the `day`
  block's owner is `mind/music.py:340 nightly()`, which writes it with the
  nightly's own `target_date`, and the nightly for the 16th ran at 08:45Z.

**And the one thing the step line cannot settle, with the reason it cannot.**
`app.py:3946` sets `loop.roon_now_playing = now_playing_source(...)` — step 4's
writer, created because the reader had none. Post-publish **every** skip has
been `unreachable`, and `briefing_music.py:177-184` consults the probe *before*
calling the reader, so **the source has never been reached** and no row says
whether it is the real one or `None`. Two constructs make that unobservable
rather than merely unobserved, and they compose:

```
app.py:3942          with contextlib.suppress(Exception):      # the wiring
app.py:3946              loop.roon_now_playing = now_playing_source(...)
briefing_music.py:129    else getattr(mind, "roon_now_playing", None),   # the reader
```

**THIS IS THE FAULT 211 STEP 2C REPAIRED, IN THE SAME FILE, ABOUT 790 LINES
AWAY.** If `now_playing_source` or `load_integration_env` raises, the attribute
is never set, the `getattr` default hands the scrobbler `None`, the stub
behaviour returns, and the symptom is a `skipped` row indistinguishable from
waiting for the core — no log line, no swallow row, no `SWALLOWED_SITES` entry.
The fail-open default is *right* (a broken music source must not take the mind
down) and that is exactly why `getattr` must not be the thing delivering it.
The evidence says the wiring probably succeeded — `/health.integrations.credentials`
reads `ROON_CORE: True` through the same `load_integration_env`, and
`now_playing_source` needs only that key — but **"probably" is the whole
finding**: 211 step 2c declared the two attaches loud so that a registration
failure could never again look like a quiet night, and this seam is still
silent. The repair is the same shape and now cheap, because the site list and
the row exist: a `try/except` that logs at ERROR and writes a swallow row under
a new declared site. **Not done here** — it is brain code outside 215's span
and not a step-line read; it is routed to the planning session as a
candidate with this file:line pair (`app.py:3942` at origin/main `789bcf23`;
the live tree numbers it 3921, which is why the citation is pinned to a tree).

**What still waits on Ryan**: `tools/roon_pair.py`, his Enable click, the
script's second run, and the first asked-for play. All four are behind one
condition — the core answering — and none of them is behind this box.
`ROON_TOKEN_FILE` is present in the env (his line landed) and
`ROON_VOLUME_CAP` is absent, which is fine: `roon.py:780` takes the
conservative default and says a bad value does the same.
