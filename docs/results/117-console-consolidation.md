# Task 117: the console consolidated, the Organism's version kept

Ryan, 2026-09-29, in the cloud session. He first asked for a sweep: "Since the
two views of the console were developed at different times with different
intentions, can you do a sweep of the console code and identify any
refactoring that should be done". Then: "Address all items. Prioritize the
"Organism" view of the console where duplication exists".

- **Who and where:** a cloud Claude Code session on branch
  `claude/hexapod-development-bj93yu`, from `f1b805e`.
- **Repo only:** console code and tests; no brain route, box or robot was
  touched.
- **Two commits:** the behavioural changes land first on the file in its old
  order; the second commit is the pure move. That way the first diff can be
  read, and the second is proven below to move lines without editing them.

## 1. The sweep's findings, and what was done with each

| # | finding | done |
|---|---|---|
| 1a | Two person pages: Room drew its own (tiles, bank, wakes, the mint crop) beside World's uniform page | Room's names link to `#/world/person/<key>`. What only Room showed (the pictures, the wakes table, the unconfirmed-name note) moved to the World page. Room's copy is deleted |
| 1b | Two transcript renderers: the Live view and the chat panel each carried the task 51 rules | One `transcript(log, opts)` holds them; the panel and Live's Transcript both use it. `stream.on` now returns its own unsubscribe |
| 1c | Two camera pictures: Room drew the thumbnail its own way | Room uses the camera strip (frame plus face boxes), as Perceive › Camera does |
| 1d | Two crop loaders (Room's crop card, People's stranger card) | One `mintPicture(pid, which)`; it releases the blob URL once the image has decoded |
| 2a | Mute and volume in three places (the top bar, the Robot panel, Knobs) | The Robot panel's controls are gone; it keeps the note on what the controls do. The Knobs page still lists `robot.volume` as one row of its generic editor, which is the switchboard's job |
| 2b | Three unit renderings (Overview, Robot, Health) and two sets of brain tiles | One `unitsTable(units, {actions})` (Overview reads, Robot adds the buttons) and one `brainTiles(h)` (Overview and Health). Health keeps only what is its own: the probe bodies and the raw health |
| 3a | Live mode was 11 tabs; six were also domain pages | Live keeps Overview, Transcript, Prompt, Ledgers. Room, Faults, Affect, Route, Speech and Nights are `nav: false` domain pages. The router resolves `#/room` to `#/world/room` without rewriting the address, so every old link still lands, now on the organism |
| 3b | "Not yet" had three items left | Retired; the three are lines on Settings › Robot's "Not built here" card |
| 3c | "Live" was a mode and a tab; Home's first tab read "Map" | Labels "Organism" and "Transcript"; the ids are unchanged, so no address moved |
| 4 | Four polling mechanisms; six views ran bare `setInterval`s that ignored Pause and hidden tabs | One `every(ms, fn)` owns every interval (the shared poller runs on it too) and skips while paused or hidden. The Pause button now pauses every poll |
| 5 | Section banners out of order and stale; code sat where each task appended it | Reordered into core, shared helpers, shared widgets, Home, Live, Settings, the chrome, and start-up, under accurate banners (section 3) |

## 2. Verified

**Tests.** `tests/contract/test_console_spa.py` has 68 tests (was 64).
- New: one transcript for both users; every poll honours Pause and a hidden
  tab; one person page and it is the organism's; the Not yet view retired
  with its items in Settings; a domain's page reached from the organism,
  with old links still landing.
- Rewritten for the removed duplicates: the controls, the volume default, the
  chat panel, People, the view list.
- The contract suites: 843 passed, 4 skipped.

**Mutation audit** (`bench/117/cloud/mutate.py`, `mutate.txt`): **15
mutants, 15 caught**, with the bundle sha256-identical afterwards. The first
run was 13 of 15. Both holes were weak assertions:
- the routing test checked the alias line and not the guard in front of it,
  so `if (false)` passed;
- the "Not yet" test checked the routes' text and not the card's lines.

Both were strengthened and seen to fail.

**Headless looks** (Chromium 141.0.7390.37):
- **`bench/117/cloud/look_117.mjs`** (look-117.json and screenshots):
  - `#/room` renders World › Room with the World tab lit, the map, the
    camera strip, 4 links to World person pages, and no inline person card.
  - An unnamed stranger's World page shows 2 pictures and a Wakes card; a
    named person's shows 0 pictures.
  - Robot has one units table with 15 buttons (5 units × 3), and one volume
    input (the top bar's).
  - Live's tabs are Overview, Transcript, Prompt and Ledgers, and the
    Transcript draws history as bubbles.
  - **With Pause on, 0 `/api/health` polls in 12 s on Overview; after
    resuming, 2 in 7 s.**
  - No page errors.
- **Task 114's sweep of both stores** (`look-114-sweep.json`): 622 fields
  compared with its recorded run, and 3 differ. All three are intended: Room
  lost its inline "Person" card (seeded and empty), and the World person page
  gained "Wakes". No CSP refusal and no page error.
- **Task 114 Part D's drive** (`look-d.json`): the chat panel on the shared
  transcript drew my message once, streamed one reply that then settled, and
  left nothing pending. The top bar and the camera strip were unchanged.
- **Task 116's drive:** People, Hearing, Voice and Danger unchanged.

**Bundle:** 248,412 B raw and 74,629 B gzipped (was 252,696 / 75,534), 4,690
lines, longest line 250 characters.

## 3. The move, proven

The second commit changes only the order. The script moved whole blocks,
found by their first lines, never by line numbers. Numbered banners became
sub-headings with their words kept, and new mode banners were added.

**The check:** the pre-move and post-move script bodies were compared as
multisets of non-blank lines, banner lines aside. **0 lines are missing, and
all 19 added lines are banner comments.** The views are still pushed in the
same relative order within each mode, so every tab list is unchanged.

**Top-level order was checked for temporal-dead-zone faults.** `DOMAINS`
still follows the helpers it evaluates at load. The one-time listeners and
`dock` still precede start-up. And every look above ran on the moved file.

## 4. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 488 files
  (population `git ls-files`).
- **`make test`** on the final tree, 2026-09-29 from about 23:37:39Z to
  23:45:24Z (the log's close):
  - **6,858 passed, 30 skipped, 1 xfailed, exit 0**, with zero anchored
    `^FAILED `/`^ERROR ` lines;
  - the bundle's last write (23:37:05Z, the mutation harness's
    byte-identical restore) and the test file's last write (23:37:26Z) both
    came before the run began;
  - the 30 skips are results 114 section 6's population.
- **The first commit (the behaviour, in the old order)** was checked by the
  console contract suites on its own tree before it was committed (the
  commit message carries the count). The whole-tree receipt above is the
  second commit's, whose only bundle change is the proven move.

## 5. For gx10-1

Console only, so it is live on pull, with no brain restart. Old addresses
keep working (`#/room`, `#/faults`, `#/affect`, `#/route`, `#/speech`,
`#/nights`); they now open under the map. The `#/notyet` address falls back
to Home, as any unknown address does.
