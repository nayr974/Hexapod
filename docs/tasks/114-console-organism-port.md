# Task 114: the Organism View, ported from what RRRobot actually built

Written 2026-09-29 by a cloud Claude Code session (repo-only; no box touched)
from Ryan's direction of the same day: "The console was ported from the RRRobot
to the Hexapod project. During this, the initial code review missed the
'Organism' view of the web console. The last development effort recreated some
of this in the form of tabs, but it didn't successfully port the intended
design. The original design of the 'organism' view had summary card views for
each child page at the top level, in columns. Each summary view could be clicked
into for a more detailed view. Additionally, messages / interactions between
layers of the robot were visualized with a moving pulse animation. I'd like you
to continue the effort to port / recreate the 'Organism' web views (but not
exactly, as features and requirements have changed from the RRRobot project)",
and, mid-task: "make sure you fully understand what the old console was doing,
as the previous effort seemed to miss quite a lot".

Task 112's research draft (`docs/tasks/drafts/console-organism-view-research.md`)
read the SPEC and listed the route strings; it did not read how the pages were
put together, and Part C built from that list. This brief is the reading of the
code: `nayr974/RRRobot` at `3d074cd`, `brain/reachyd/web2/` (index.html,
style.css and 21 modules, 5,393 lines, every one read for this brief) and
`docs/build-notes/console-v2-spec-2026-06-12.md` rev 3 (406 lines, read
whole). Line references below are to that commit.

## 1. What RRRobot's console was

### 1.1 One visual grammar: a parent card with child columns hanging off it

`tree.js` (M6, "Ryan's bottom-up redesign") is the whole idea. A page is a
PARENT card and a row of child COLUMNS, each joined to the parent by an SVG
connector (an org-chart elbow, redrawn by a `ResizeObserver`). The same
scaffold is used at two levels:

- **Home** (`home.js`): the parent is "The Organism" map card; there is one
  column per domain, and each column's connector runs up into ITS OWN node on
  the map (`anchorFor: id => #node-${id}`).
- **A domain page** (`main.js:renderDomain`, parts.length === 1): the parent is
  THE SAME MAP, with the domain's node marked active (`.node.on`), and the
  domain's section columns all connect up into that active node. There is no
  separate domain card and no sub-navigation: "the section columns ARE the
  sub-navigation" (M6.2).
- **A leaf page** (parts.length > 1): the map again at the top, as navigation
  (the active node routes back to the domain page), and the full detail below.

**The map is on every organism page.** `main.js`: "The Organism map renders on
EVERY page (Ryan, M6.1: it IS the navigation)". Information gets more detailed
the deeper you go: map badges, then column summaries, then leaf pages, then L3
entity pages.

### 1.2 The map and the pulses between layers

`map.js`: six nodes in one row (WORLD, PERCEIVE, FEEL, THINK, ACT, REMEMBER),
each with a title and three badge lines from `/web/overview`, joined by five
edges. Three kinds of motion, "alive, not strobing" (per-node throttles of
1.5 s and 2 s):

- **Edge pulses**: a dot travels an edge from one node to the next for a
  cross-domain message. From SSE: `user_message` on WORLD's edge,
  `assistant_delta` (throttled to one per 900 ms) and `wake` on THINK's,
  `tool_call` on ACT's. From poll diffs: a new appraiser thought rings THINK
  and bubbles THINK to ACT; a fired intention does the same; a fresh VLM
  person-state read bubbles PERCEIVE to FEEL.
- **Node flashes**: an intra-domain change (mood or its reason changed, a drive
  moved 0.05, objects or gist changed, who is present changed, a scene event
  emitted, acts today, becoming's date or faculty count).
- **A ring on THINK** for the monologue, distinct from the flash.

### 1.3 The cascade (M6.4, M6.5)

`tree.js:setBlock` is a change-detecting renderer. When a summary block's
CONTENT changes (the diff signature strips relative ages, cache-busting query
strings, decimals and bar widths, so drift does not count), the block
flashes, a dot travels UP its column's connector, and the parent node flashes
on arrival; edge pulses leaving that node WAIT for the in-flight dot
(`holdEdge`). The downward leg (M6.5 #8): when the map's own event detectors
flash a node, a dot travels DOWN that domain's connector and the column
flashes. Cascade arrivals do not notify, so up and down cannot echo.

### 1.4 The Home columns (`home.js`, M6.3 density pass)

Tuned for a 1400 x 876 tablet, about 550 px of roll-up per column, no
scrolling. Every block is an `<a class="oblk">` linking to its child page:

| column | blocks, each a link to its child page |
|---|---|
| World | objects (count, classes, 3 newest crops), room (camera ok, in view, swept), people (faces, voices, a crop each), person (the VLM affect read) |
| Perceive | camera (live frame, valve, pose, compact radar), scene events (doing, 3 newest with salience), heard (latest utterance), gist, activity today, ambient audio, body (soma) |
| Feel | mood (emoji, label, v/a, why, resting), needs (drive bars), today (v/a sparkline, 24 h), taste, interests, opinions, concept-tastes |
| Think | inner voice, warm recall, unconscious thoughts (tier-coloured), intentions, curiosities, pursuit, idle cognition, goals, rhythm, prediction; plus an unread-note chip |
| Act | compulsions (act-readiness bars, urges, gates), today (acts, mic, robot link), recent runs (12 h, proactive silent rate, last 4), rituals |
| Remember | people (warmth, last seen), knows (counts), lately, becoming, self-portrait |

Block kinds: `over` (from the one overview poll, 5 s), `iv` (the inner-voice
view, 5 s), `once` (a one-shot fetch, re-pulled every 2 min through
`setBlock` so real changes join the cascade), `camcluster`.

### 1.5 The domain columns (`domaincols.js`) and the leaves

Each domain page's columns hold a DENSER summary of what the leaf shows in
full ("summarized view, title routing to the leaf"). Leaves by domain:

| domain | leaves (`#/<domain>/<leaf>`) and L3 pages |
|---|---|
| World | room (complete in its column: ROOM.md verbatim, tracker snapshot), objects (class groups of crop cards, detections table, describe-frame, wipe) and `objects/<instance>`, people (faces and voices with deletes) and `faces/<name>` crop pool; person-state and presence-today (24 h presence and valve ribbons) columns |
| Perceive | camera (large frame with skeleton and boxes at 2 Hz, radar, health, who's here, anonymous persons, valve, affect read, last glance, bodies, gist, SEV stream), gist (read plus canon), activity and `activity/<name>`, events (SEV table with gate knobs), ambient (live audio scores, lamps), body (soma vitals) |
| Feel | mood (uPlot v/a/readiness/doze and needs charts, mood detail, nudges), taste, interests (with delete), opinions (with delete), concepts (with moment-memory) |
| Think | voice (monologue with tier filter, glance and watcher, intents incl. durable, notes, a state-of-mind summary), innervoice, warmrecall, curiosities (real vs arms) and `curiosities/<id>` (trigger editor), idle, pursuit, correspondence (mark read), goals (snooze, delete), intentions, rhythm (7 x 24 heat table), prediction (rolling Brier chart, D3 consumption log) |
| Act | compulsions (readiness, urges, held queue, dampers, gates), runs (hourly outcome chart, trigger filter, 48 h ledger), rituals (editable) |
| Remember | becoming and `becoming/log`, story and `story/archive` (eras, threads, days with beats), reflection (soul, safety floor editor), things (pin, forget), people and `people/<name>` (warmth, facts, notes) and `people/archive` |

### 1.6 The chrome and the other two modes

- Three modes, Reachy (the organism) / Wall / Settings, and a centred page
  title. Status strip: a worst-of health dot with a popover (appraiser down
  or stale data red; camera dark or robot offline amber), a volume slider,
  the mic MUTE BUTTON (writes), the pause, the SSE state.
- **A chat dock on every page** (`chat.js`): history, SSE bubbles, send,
  tool and wake chips (wake chips link to the runs ledger), inner-voice
  bubbles, collapsed wake prompts, speaker colours and relabel, pin as a side
  panel, session reset.
- **Wall** (`wall.js`, `cards.js`): the parked M1.5 dashboard, a drag-to-
  reorder, size-cycling, hideable card grid with presets saved to
  localStorage; `?tab=live` lands there.
- **Settings**: model tiers, backend, the grouped knob switchboard (bool
  groups, int and float dials), robot control, health, TTS voice, STT word
  fixups, scheduler jobs, the robot's `.env`.
- The camera strip (`livestrip.js`): the frame every 5 s (2 Hz on the camera
  leaf) with pose skeletons and object boxes on a canvas; `radar.js`, an
  egocentric bearing map with the camera's field-of-view cone.
- `sparks.js`: ribbon, multi-series sparkline, stacked microbars, heat row;
  `viz.js`: vendored uPlot for the leaf charts.

## 2. What task 112 built, against that

Task 112 Part B's server surface is sound and is kept (`/api/overview`,
`/api/series`, the mind domain routes, the census, the rhythm grid). Part C:

| RRRobot | Hexapod after task 112 |
|---|---|
| map as an SVG pipeline with edges | a row of cards with `›` characters between them |
| pulses travelling along edges between layers | a 2 px flash on a node's top edge; no motion between nodes; World listened only for `perception`, which has no producer, so it never flashed, and Perceive flashed on every `frame`, tool calls included |
| one summary column per domain under the map | none: Home is the row of cards and a Quiet card |
| the map on every organism page as the navigation | map on Home only; domains reached from a tab row |
| domain page = map + section columns hanging off the active node | a header card and a grid of FULL section cards |
| summary columns linking to leaf pages | no leaves: a section is shown in full or not at all |
| the cascade, up and down | none |
| leaves hold the real detail | the real detail views (Room, Faults, Affect, Route, Prompt, Speech, the transcript, Nights) are tabs under Live, reachable from no domain |
| chat dock on every page | the transcript is a Live tab |

## 3. What changes deliberately, and why

- **No text of his on the summaries.** Hexapod's contract serves the mind
  domains as counts, ages and labels (`console-api.md`, B.3), and the overview
  carries no text. RRRobot's columns printed heard utterances, curiosity
  questions, preoccupations, the inner voice. The summaries here carry counts,
  labels, ages and shapes; a leaf that already shows text (the transcript, the
  Speech day, the Prompt view) keeps doing so behind the token as today.
- **The strip reads the mic and never writes it** (task 112 C.1, Ryan's
  switch). RRRobot's header had a mute button.
- **Pulses are drawn only from messages that exist.** The stream carries
  `run_state`, `assistant_delta`, `frame` (user_message, tool_call, wake),
  `turn`, `job`, `knob`, `integration`, `health`; `perception` and `mood` have
  no producer (`brain/console/events.py`). World, Perceive and Feel move from
  what changed between two overview polls, and the page says so.
- **No uPlot, no canvas.** The bundle stays one hand-written file under the CSP
  (`test_no_line_is_minified_or_vendored`, the chart-primitive tests).
- **Live stays the debugging wall** (A.1, Ryan's "One page"); RRRobot's Wall
  was the parked drag-drop grid. The Live tabs remain and the same views are
  ALSO the leaves of their domains, which is RRRobot's card-mode/full-mode
  idea: one component, two homes.

## 4. The build

B.1. **The map component**: six nodes with the overview badges, the adjacent
wires plus two skip wires (heard words go PERCEIVE to THINK past FEEL; speech
goes ACT back out to the WORLD), and a dot that travels a wire for each
message. One component, drawn on Home, every domain page and every leaf.

B.2. **Home**: one column per domain under its node, joined by a connector;
one summary block per child page, each a link into it; the cascade both ways.

B.3. **Domain pages**: the map with the domain's node active and the section
columns hanging off it by elbows; each column the section's summary; the
column opens the leaf.

B.4. **Leaves** at `#/<domain>/<slug>`: the map, a sibling row, the section in
full, the raw JSON. The stranded views become leaves: Room (World), Faults
(Perceive), Affect (Feel), Route and Prompt (Think), the transcript and
Speech (Act), Nights (Remember).

B.5. Out of this task, named so they are not lost: a chat dock on every page
(there is no send route in the contract, so it would be read-only unless one
is added: Ryan's call); the camera strip with face boxes over the thumbnail
(needs `PERCEPTION_FRAME_SNAPSHOT=1` to show anything); the radar; a health
dot with a popover; the Wall's drag-drop layouts.

## 5. Done means

- Every RRRobot structural element in section 1.1 to 1.3 has a Hexapod
  counterpart or a line in section 3 saying why not.
- `tests/contract/test_console_spa.py` asserts the structure (the map on every
  organism page, a column per domain, a leaf per section, pulses only from
  named stream events) and each new assertion is seen to fail first.
- `make lint`, `make test` green on the tree that is pushed.
- The page is rendered headless against a seeded store and an empty one, and
  the screenshots are in `bench/114/`.
- Results in `docs/results/114-console-organism-port.md`.

No box is touched: the console is served from the working tree by the brain on
gx10-1, so a pull there publishes it on the next request with no restart
(task 112 C.1); that pull is gx10-1's, under the pull rule.
