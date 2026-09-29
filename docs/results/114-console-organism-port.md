# Task 114: the Organism View, ported from what RRRobot built

Brief: `docs/tasks/114-console-organism-port.md` (its sections 1 to 3 are the
reading of RRRobot's `brain/reachyd/web2/`, 5,393 lines at `nayr974/RRRobot`
`3d074cd`, and the gap list against task 112). Built 2026-09-29 by a cloud
Claude Code session on branch `claude/hexapod-development-bj93yu` from `main`
at `9b142da`. **Repo-only: no box, no unit, no store and no engine was
touched.** The console is served from the working tree by the brain on gx10-1,
so it goes live when gx10-1 pulls (StaticFiles reads the file per request, no
restart; task 112 C.1), and that pull is gx10-1's under the pull rule.

Tooling here: Python 3.12.3, fastapi 0.141.1, uvicorn 0.52.4 (the repo's `uv
sync`, no extras); node v22.22.2 and Playwright 1.56.1 with Chromium 1194 for
the headless look only (a bench tool; node is not part of the bundle and is not
on the GX10s).

## 1. What was built

All in `console/index.html` (one file, as ruled in task 112 Part C).

**B.1 the map as a component** (`organism()`): the six nodes with the overview
badges (the same `NODES`/`CELL`/`field()` as task 112, so the null-first
rule is unchanged), seven wires, and a dot that travels a wire for each
message. The wires are the five adjacent pairs plus two that skip:
PERCEIVE to THINK (heard words do not pass through FEEL) and ACT back out to
WORLD (speech into the room, the loop). One component, drawn on Home, on every
domain page, on every child page, and above the object, person and mind domain
pages, as RRRobot drew it ("The Organism map renders on EVERY page (Ryan,
M6.1: it IS the navigation)"). A node opens its domain; the active one opens
it from a child page, which is the way back.

**What moves a pulse** (`flowFor`, `FLOWS`, `POLL_FLOWS`), drawn only from
names the bus publishes (`brain/console/events.py`) and frame types the brain
builds (`brain/body/frames.py`):

| message | flow | colour |
|---|---|---|
| `frame` user_message, trigger `voice` | WORLD, PERCEIVE, THINK | coming in |
| `frame` user_message, trigger `presence` | WORLD, PERCEIVE, THINK | coming in |
| a run's first `assistant_delta`; a `frame` tool_call | THINK, ACT | deciding |
| later `assistant_delta`, at most one a second | ACT, WORLD | going out |
| `turn` | ACT, REMEMBER | kept |
| `run_state` | ACT flashes (ERROR in red) | |
| `frame` wake | THINK rings | |
| poll: who is present changed, or a new describe | WORLD, PERCEIVE | coming in |
| poll: the mood's label changed or a float moved 0.05 | FEEL, THINK | deciding |
| poll: objects, faults, rest, preoccupation or rhythm cell, becoming | that node flashes | |

`perception` and `mood` are listened for but have no producer on the stream
today, and the page says so under the map. A dot never runs while the reader's
system asks for reduced motion (the node still flashes), and one runs per wire
per direction at a time.

**B.2 Home**: under every node a column of summaries, one block per child
page, each an `<a>` into that page, joined to its node by a connector.

**B.3 domain pages**: the map with the domain's node active and one column per
child page fanning off it by org-chart elbows, each the page in summary with
the route it reads under it. No separate domain card and no page list: "the
section columns ARE the sub-navigation" (RRRobot M6.2).

**B.4 child pages** at `#/<domain>/<page>`: the map, a sibling row, the section
in full with a reload and its raw JSON, and, where a page already existed for
it, that page itself. The pages task 112 left under Live and reachable from no
domain are now each the child page of the section that summarises them:

| page (still under Live too) | now under |
|---|---|
| Room | World › Room |
| Faults | Perceive › Faults |
| Affect | Feel › Mood now |
| Route | Think › Decisions |
| Prompt | Think › What it was told |
| Live (the transcript) | Act › Conversation |
| Speech | Act › Speech today |
| Nights | Remember › Becoming |

Sections added: Perceive › Hearing (`second_pass.ms`), Feel › Opinions and
Think › Intentions (mind domains), Think › Decisions and What it was told, Act
› Conversation, Speech today and First sound (`first_sound.speech_end`, the
speech_end-anchored true leg). Perceive's Faults section now reads
`/api/perception/faults` by episode instead of filtering sixty ledger rows for
"fault". 34 sections in all, and Home carries one block for each.

**The cascade** (RRRobot M6.4/M6.5): a summary whose content changed flashes
and a dot climbs its connector to the node; a flow landing on a node sends a
dot down to its column on Home, and on a domain page down to the columns that
read the poll. Change is measured on the text with relative ages and decimals
taken out, and a block's first render is never a change.

**Summaries read the way task 112's sections did**: in turn through
`loadInTurn` (the `Semaphore(1)` reason, and a shed read now waits the
`retry_after_s` it is given and is tried once more), the slow ones again every
two minutes unless paused (RRRobot's cadence), the overview ones on every
poll with no request of their own.

**A defect fixed on the way**: the Route view's table read `decision`,
`floor` and `run`, keys `/api/mind/route` does not serve (B.5 removed
`decision`; the other two were never written), so three of its columns were a
dash on every row. It now reads `lane`, `tier` and `suggest`, the writer's
own keys, and says why on the page.

## 2. What was deliberately not carried (brief section 3)

- **No text of his on a summary.** RRRobot's columns printed heard
  utterances, curiosity questions, the inner voice. Here a summary is counts,
  labels, ages and shapes: a state row's summary shows only values that pass
  the contract's label test (24 characters or fewer, no space), the Decisions
  summary counts `suggest` labels and never reads `why`, the prompt summary is
  sizes and an age and never `said`. Pages that already showed text
  (transcript, Speech, Prompt, Route) show it as before.
- **The strip reads the mic and never writes it** (task 112 C.1).
- **No uPlot and no canvas**; the four hand-rolled SVG primitives.
- **Live stays the debugging wall**; RRRobot's parked Wall was not rebuilt.

Not built, named so they are not lost (brief B.5): a chat dock on every page
(no send route exists, so it would be read-only unless one is added); the
camera strip with face boxes over the thumbnail (and it shows nothing unless
`PERCEPTION_FRAME_SNAPSHOT=1`); the radar; a worst-of health dot with a
popover; the Wall's drag-drop layouts.

## 3. Looked at, not only asserted

`bench/114/cloud/look_server.py` is task 112's throwaway brain
(`bench/112/gx10-2/c6_server.py`) on 127.0.0.1 with its own temp store and
token, the emit hook taking a JSON body so a `frame` can carry its `type`
and `trigger`; `C1_SEED=1` on :18793 (seeded untidy, by calling the writers)
and `C1_SEED=0` on :18794 (EMPTY). `bench/114/cloud/look.mjs` rendered 28
organism pages per store at 1400 x 900, three at 390 x 844 and two in dark
mode, and published real events on the seeded brain's bus. Final run
finished 2026-09-29T21:10:21Z (the report's mtime), report `bench/114/cloud/look/look.json`, a subset of the
screenshots beside it:

- all 56 desktop renders (28 pages x 2 stores): six nodes, seven wires, the
  right node active, no page exception; no sideways scroll on any of those
  or the six phone renders;
- one error box on each store, the Prompt view's own 503 on
  `#/think/what-it-was-told` ("this brain has no context assembler"), which
  is that view's existing answer on a brain with no assembler; the summary
  above it says "unavailable" in amber rather than red;
- the pulses, sampled every 40 ms for 1.6 s after each publish: a voice
  `user_message` put one `in` dot on the wires, a first `assistant_delta` one
  deciding dot, a second one an `out` dot, a `turn` a `keep` dot, a
  `tool_call` a deciding dot, and a `job` (the control, no flow) **none**. The
  `turn` window also held one plain dot: a summary climbing to its node,
  because the seeded describe had aged out of the 300 s rate window between
  two polls, which is a change the cascade should show;
- the empty store renders dashes with the API's reasons, "no rows", "not
  written yet" and grey dots; no zero stands in for an unwritten number.

Found by looking and fixed before the final run: the adjacent wires were too
faint in the light theme and the gap they cross too short (RRRobot's was 15
px as well) for a dot to read as moving; columns stretched to the tallest;
the rhythm heat row wrapped to three lines in a column; column titles were
repeated inside their blocks on domain pages; a key like `anon:2` broke across
a summary row.

## 4. Tests

`tests/contract/test_console_spa.py`: one test re-pointed and seven added
(47 to 54).

- `test_the_domain_pages_load_their_sections_one_at_a_time` follows the loop
  to `loadInTurn` and asserts every page reaches it.
- `test_the_section_table_is_read_the_way_the_bundle_reads_it` shows the
  table parser a table it must find rows in.
- `test_every_section_has_a_summary_and_its_own_address`: a glance for every
  section; unique slugs; none shadows `obj/`/`person/` under World, and a Think
  section takes a mind domain's address only when its child page IS that page.
  **Its first run found one**: Think › Intentions answers at
  `#/think/intentions`, the mind domain page's address. Its page is that page,
  now with the map around it, so the rule was written for exactly that case.
- `test_a_summary_never_prints_his_words`.
- `test_the_map_is_on_every_page_of_the_organism`.
- `test_pulses_travel_only_on_messages_the_stream_carries` (names checked
  against `events.CONTRACT_EVENTS`/`EXTRA_EVENTS`, frame types against
  `frames.py`, every hop against a drawn wire).
- `test_the_cascade_climbs_and_descends`.
- `test_the_stranded_views_are_child_pages_of_their_domains`.

Two of the new assertions were wrong on their first run and were corrected
before anything else was: the prose check matched `.intent` inside `.intents`
(now whole names), and the summary check did not know the `over:` form.

**Mutation audit** (`bench/114/cloud/mutate.py`, `mutate.txt`): the unmutated
bundle run first (54 of 54 passing, the audit stops on a red baseline); eleven
mutants, one or more per new or changed test, each applied, the one test run
and read from anchored `^FAILED`/`^PASSED` lines, the file restored and its
sha256 compared (`2b5aa821…` before and after): **11 caught, 0 holes**.

Bundle: 209,946 B raw, 62,485 B gzipped (caps 393,216 / 98,304), 3,945 lines,
longest 522 characters (the 600-character tripwire untouched).

## 5. Gates

- `make lint`: ruff clean; shadow-lint clean (population `git ls-files`).
- `make test` (the row-keys lint, then the whole `tests/` tree), 2026-09-29,
  about 21:04 to 21:12Z: **6,797 passed, 30 skipped, 1 xfailed, exit 0**,
  zero anchored `^FAILED `/`^ERROR ` lines. The two code files were last
  written at 21:03:27Z and 21:03:45Z, before the run began; only
  `docs/` changed after it.

## 6. What the receipt could not see

This box is neither GX10, so thirty tests skipped, re-listed with `pytest -rs`
over the same tree (exit 0; the skips counted from their own `SKIPPED [n]`
lines, 30, because `-q` printed no totals line). None reads the console:

| n | why | where it runs |
|---|---|---|
| 11 | perception's cv2 overlay (`test_sev_speech_onset.py` 10, `test_perception_sev.py` 1) | `make test-overlay` |
| 1 | `test_perception_faces.py`: cv2 comes from the unit's overlay | the overlay |
| 6 | Tier A or the tiers not answering (`test_context.py` 5, four at :8000 and one at :18300; `test_model_gateway.py` 1) | gx10-1 |
| 5 | the enrolment replay spends real Tier A decode, `--live` | gx10-1 |
| 3 | no `bge-small-en-v1.5` snapshot | a GX10 |
| 2 | no Qwen tokenizer | a GX10 |
| 2 | the golden replays: recordings live in gx10-1's `~/bench-archive/31` | gx10-1 |

The change touches no perception rule, no engine route and no Python module,
so none of these gates asserts anything this task changed. `make test-orders`
and `make test-clock` were not run here; the new tests read the bundle's
source and a repo file, touch no clock and no process-wide singleton.

## 7. For gx10-1, when it next pulls

Nothing to restart: `console/` is served from the tree per request. The pull
publishes the page the moment it lands, and it is gx10-1's under the pull rule
("keep HEAD at the last receipted commit between landings"). The first look on
the robot's own store is the check this box cannot make: the live overview has
real ages and a real stream, the prompt ring exists (the one error box above
is a harness without one), and the pulses will run on Ryan's actual turns.
