# Task 120: the Speakers page and the top bar's health dot

Ryan, 2026-09-30, in the cloud session: "Let's tackle all four in order."
This is the fourth item: a speaker-relabel view, and a worst-of health dot
in the top bar with a popover. The first two items are results 118, and the
third is the brief in `docs/tasks/119-voice-clone-to-gx10-2.md`.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `6a571cf`.
- **Console only:** no brain route changed, so this is live on pull with no
  brain restart. No box, store or robot was touched.

## 1. What was built

### 1.1 The top bar's health dot

**What was wrong:** the brain chip was set by Overview alone, so on every
other page it showed whatever Overview had last read.

**What it is now:** a button whose dot is the worst of every reading
`/api/health` carries, polled every 10 s on every page through `every()`, so
Pause and a hidden tab stop it. The readings, in order:
- the brain's status: `ok` is ok, `warming` is warn, anything else is bad;
- the store: open is ok, and not open is bad;
- each of this box's units (task 118): `failed`, or a probe that did not
  answer 200, is bad; `active` is ok; anything else is warn;
- each engine: a 200 is ok, any other answer is bad, and "not probed" is
  warn.

An `/api/health` that does not answer is one bad reading, "console api", with
its error.

**The label** is "health ok", or the worst reading's name with a count and
"down" or "unsure", for example "tts +2 down".

**A click opens a popover** listing every reading with its level and what it
said, when it was read, and a link to Health for the probe bodies. It closes
on Escape or a click outside. A brain before task 118 reports no engines, and
the popover says so.

Overview no longer writes the chip itself; it passes its own read to
`healthDot(h)`.

### 1.2 Settings › Speakers

`POST /api/speakers/{id}/relabel` has existed since task 34 with no page. The
page has two cards:
- **"Voices heard":** user turns carrying a diarizer tag and an epoch, from
  the newest 60 turns. Typed turns carry no tag and are not offered. Each row
  shows the turn number, when, the tag and epoch, any name already bound to
  that exact turn, the first 90 characters heard, and a box to name it.
- **"Names given":** the `speaker_bindings` rows (key, name, by, confidence,
  first turn, when).

**The rule that shaped it:** a binding is keyed by the turn,
`<speaker_epoch>:<turn_seq>:<speaker_N>` (migration 0014). The diarizer's
tags renumber, and a key short of the turn becomes a standing map that the
next lone speaker inherits (the route's docstring). So every form sends the
WHOLE key, built in `binder.binding_key`'s order, and never the bare tag.
The page says a name applies to that turn only.

**After a name is sent,** the page says whether the robot was told. The
route's `clients` is the number of connections the frame was queued to, and
0 means only the store has the name.

**The page does not poll,** because a refresh would wipe a name being typed.
It re-reads after a name lands, or on its refresh button.

The Robot page's "Not built here" card drops the relabel line, and the tab
order is People, Speakers, Voice.

## 2. Verified

**Tests** (`tests/contract/test_console_spa.py`, 71 pass):
- Two new tests:
  - `test_the_top_bar_dot_is_the_worst_of_every_health_reading`;
  - `test_the_speakers_page_names_a_voice_one_turn_at_a_time`, which also
    asserts that the brain's own `binder.binding_key` builds the string in the
    order the page does.
- Updated: the view list and the two Robot-card tests.
- **The route checker learned a middle parameter.**
  `test_every_api_path_the_spa_calls_is_a_route_in_the_contract` read
  `"/api/speakers/" + encodeURIComponent(key) + "/relabel"` as
  `/api/speakers/{}`, which matches no route. It now reads the suffix as well,
  so the suffix is checked too. It skips the bare prefix only when every use
  of that prefix carries a suffix, so a bare second use is still checked.
  Both halves were seen to fail (mutants 7 and 8 below).

**Mutation audit** (`bench/120/cloud/mutate.py`, `mutate.txt`):
- The unmutated suite ran first and was green.
- **8 of 9 mutants were caught,** and the bundle was sha256-identical
  afterwards (`4e34549cd55abfb7…`).
- The first run caught 7. "Boot never starts the dot" survived because a
  commented-out call still contains the text `startHealthDot()`. The assertion
  now requires an uncommented line and catches it.
- **The one survivor, `worstOf` choosing the best reading instead of the
  worst, cannot be seen by any text check.** It was run through the headless
  look instead: the mutant's dot read `dot ok` and "health ok" over six bad
  readings, where the real code reads `dot bad`. The bundle was restored to
  the same sha.

**Headless look** (`bench/120/cloud/look_120.mjs` against `look_server.py` on
127.0.0.1:18797, Chromium 141.0.7390.37, output in `bench/120/cloud/look/`):
- **The server:** a temp store holds three voice turns and one typed turn,
  written by `Store.append` with the exact field set of the engine's voice
  path (`brain/turn/engine.py`, the `turns` append that carries
  `speaker_epoch`). Their text is placeholder words. The server's `/api/turns`
  key list was read before the page was trusted with it.
- **The dot on Speakers (not Overview):** `dot bad`, label "brain status +4
  down". The popover listed 8 readings:
  - the brain's status reads bad and "unknown", since no brain object runs in
    this harness;
  - the store reads ok;
  - the two units read warn, since there is no systemd here;
  - the four engines read bad with `ConnectError`, since nothing listens on
    their loopback defaults in this container;
  - the Health link is present, and Escape closed it.
- **The first look found one fault,** fixed before the commit: two popover
  rows were both named "brain", the in-process status and the unit. The
  status row is now "brain status".
- **Speakers:**
  - it offered 3 rows, turns 3, 2 and 1, and not the typed turn;
  - naming turn 2 "Sam" answered "Sam for turn 2; the robot is not connected,
    so only the store has it";
  - after the re-read, "Names given" held `f3484d44:2:speaker_1 · Sam ·
    console · 1 · 2`, and only turn 2's Named column read Sam.
- **Robot's card** lists backend, voice clone upload, deploy and danger ops,
  with no relabel line.
- **At 390 px** with the popover open: scroll width 390 against client width
  390, and the popover's right edge at 374.
- No page errors.

**The look server was stopped by PID.** A `/proc` cmdline listing, used to
find it, also matched the listing's own shell (the hazard CLAUDE.md names), so
it was not acted on. The pid was confirmed as the child of the `uv run`
wrapper and as the holder of the :18797 listening socket's inode in
`/proc/net/tcp`, and then killed. The wrapper exited, and the port answered
000.

**Bundle:** 258,223 B raw and 77,644 B gzipped (caps 393,216 / 98,304). The
longest line is 250 characters.

## 3. Gates

- **`make lint`:** ruff clean, and shadow-lint clean.
  - The bench scripts were checked with ruff before being committed. Four long
    lines in `mutate.py` were wrapped with no string changed, and the audit
    was re-run on the wrapped script: the same 8 of 9, and the same sha.
- **`make test`** on the final tree, 2026-09-30 02:05:34Z to 02:13:28Z:
  - **6,867 passed, 30 skipped, 1 xfailed, exit 0**, with zero anchored
    `^FAILED `/`^ERROR ` lines;
  - no file under `console/`, `tests/` or `bench/120/` was written during the
    run;
  - the 30 skips are results 114 section 6's population.

## 4. For gx10-1

**The bundle is live on pull. No brain restart is needed for this task.**

- **On a brain without task 118's restart,** `/api/health` has no `engines`
  key. The dot then folds the brain, the store and the old five units, and
  the popover says no engines are reported.
- **After task 118's restart,** the first read is the dot on any page other
  than Overview. It should be ok, or name the reading that is not.
- **Speakers' first real use** is Ryan's. A name given there reaches the
  robot only while the Reachy's socket is connected, and the page says which
  case applied.
