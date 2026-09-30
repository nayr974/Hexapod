# console

**Not a Python package, and not a JavaScript project either.**
`REWRITE-PLAN.md` section 4:

> `console/` — the SPA, fed by the brain's API and event stream

## The toolchain (task 13 Part B)

There isn't one. `index.html` is the whole application: one file, inline
`<style>` and one inline script, vanilla ES2017 with `fetch` and
`EventSource`. No bundler, no `package.json`, no lockfile, no `make` target,
no `node` — node is not installed on the GX10 and `REWRITE-PLAN.md` 6.5 names
"no build step" as a property worth keeping. Editing this file is deploying
it: `StaticFiles` reads it from disk per request, so a change is live on the
next reload with no brain restart.

**Nothing is fetched from outside this box.** No CDN, no web font, no image
host: the LAN has no internet guarantee and a console that needs one is a
console that is down when it matters. The page declares its own
`Content-Security-Policy`, `default-src 'self'`, with `'unsafe-inline'` only
because the app *is* the inline style and script of this file.
`tests/contract/test_console_spa.py` asserts all of that.

## Serving

`brain.console.mount_console` mounts this directory at `/console/` on the
brain's own listener — `http://<host>:18792/console/`, the same port as
`/robot`, `/v1/realtime`, `/health` and `/api/*`. `BRAIN_HOST` on this box is
`127.0.0.1,10.0.0.44,10.0.0.42`. `CONSOLE_DIR` overrides the directory and
`CONSOLE_STATIC=0` turns the static mount off.

The bundle itself is served **unauthenticated** — it is HTML and JavaScript
and carries no data (`docs/contracts/console-api.md` rule 6). Every `/api/*`
request it then makes carries the bearer token.

## The token

`CONSOLE_TOKEN`, from `~/.config/hexapod/brain.env` (mode 600, never in this
repo). The page asks for it on first load and keeps it in **`sessionStorage`
for that tab only**: not `localStorage`, not a cookie, not the URL, not disk.
A `401` drops it and asks again; the `lock` button drops it on demand.

One exception, and it is the contract's: `GET /api/events` is opened with
`EventSource`, which cannot set a request header, so the token travels as
`?token=` on that one subresource request — the carrier
`docs/contracts/console-api.md` defines for exactly this, scrubbed from every
log line by `brain.app.install_token_masking`. It is never the document's own
address and never reaches the DOM.

## The views

Three modes, one address space. Task 117 consolidated the views of the three
eras (the Phase 2 wall, the Organism, and task 114/116's additions): where the
console had two of something, the Organism's is the one that stayed.

| mode | tabs | notes |
|---|---|---|
| **Home** | Organism, World, Perceive, Feel, Think, Act, Remember | the map and the six domain pages. Room, Faults, Affect, Route, Speech and Nights are a domain section's own page (`nav: false`); their old `#/room`-style addresses still land, drawn under the map |
| **Live** | Overview, Transcript, Prompt, Ledgers | the debugging wall. Transcript is the view `#/live` (`GET /api/events`, `/api/turns`, `/api/runs`, the gate trace) |
| **Settings** | Robot, People, Speakers, Voice, Hearing, Danger, Jobs, Knobs, Health | every control is here or in the top bar; the Robot page's "Not built here" card names what is still not built |

One of each, since task 117:

- **a person page**: `#/world/person/<key>`, which also shows what the camera
  saw when an unnamed pid was minted, and the wakes;
- **a transcript**: `transcript()` draws both the chat panel and Live's
  Transcript, with the task 51 rules in one place;
- **a camera picture**: the camera strip (frame plus face boxes), used by
  Perceive › Camera and World › Room;
- **a units table**: `unitsTable()` on Overview, and on Robot with the
  start / stop / restart buttons. It lists this box's own units only
  (perception, brain);
- **an engines table**: `enginesTable()` on Overview, with probe bodies on
  Health. Tier A, Tier B, TTS and STT are read at the addresses the brain's
  config names, and have no buttons (task 118);
- **a mute and volume**: the top bar;
- **a health dot**: the top bar's, the worst of every reading `/api/health`
  carries (brain, store, units, engines), polled on every page, with a
  popover listing each (task 120);
- **a poller shape**: `every()`. Every view's interval goes through it, so the
  Pause button and a hidden tab stop all of them.

`tests/contract/test_console_spa.py:VIEW_IDS` is the list of views that is kept
true, because a test asserts it against the file.

## The Organism View (task 112, rebuilt in task 114)

Three modes over one address space (`#/<view>`, A.1, Ryan: "One page"):
**Home** is the organism, **Live** the debugging wall the tables above
describe, **Settings** the robot controls, jobs, knobs and health.

Home is RRRobot's web2 console as it was built, not as its spec listed it
(`docs/tasks/114-console-organism-port.md` is the reading of that code):

| address | what it is |
|---|---|
| `#/home` | the map (WORLD, PERCEIVE, FEEL, THINK, ACT, REMEMBER), and under every node a column of summaries, one per child page |
| `#/<domain>` | the map with that node active and one column per child page hanging off it |
| `#/<domain>/<page>` | a child page: the map as the way back, the sibling pages, the section in full with its raw JSON, and where one exists the full page (Room, Faults, Affect, Route, Prompt, Transcript, Speech, Nights) |
| `#/world/obj/<key>`, `#/world/person/<key>`, `#/think/<mind domain>` | entity and mind domain pages, under the map |

A dot travelling a wire is a message between two layers, drawn from the event
stream (`run_state`, `assistant_delta`, `frame`, `turn`) or from what changed
between two overview polls; the stream has no `perception` or `mood`
producer, and the page says so. A summary whose content changes flashes and
sends a dot up to its node. Summaries carry counts, labels, ages and shapes,
never his words; the pages that show text are the ones that always have.

`bench/114/cloud/look.mjs` renders every page headless against a seeded and
an empty throwaway brain (`look_server.py`, loopback only); it uses node, which
is a bench tool on a machine that has it and never part of the bundle.

On every page (task 114 Part D, Ryan 2026-09-29):

| where | what | routes |
|---|---|---|
| top bar | the mic switch and the speaker volume; the same `MuteSwitch` and volume path as Settings › Robot. The slider sends on release only | `POST /api/robot/{mute,unmute,volume}`, `GET /api/state/knobs/robot.volume` |
| bottom right | the conversation panel: his turns and the robot's replies as the engine writes them, and a box that SENDS a typed message as a `web` turn the robot answers aloud. Folded until opened; `pin` docks it as a side panel (this tab only) | `POST /api/message`, `GET /api/turns`, the event stream |
| Perceive › Camera, and its Home summary | the camera frame with perception's face boxes drawn over it, and a radar of the room in the body frame with the camera's cone. Only a body-frame bearing is placed; a camera-only one is counted, not drawn | `GET /api/perception/frame`, `GET /api/perception/faces.json?from=console` (never counted as the robot's pulls), `GET /api/perception/room` |

The frame is shown as a `blob:` URL, so the CSP's `img-src` carries `blob:`;
before that, the Room view's thumbnail was refused and had never shown.

Settings also holds (task 116):

| page | what |
|---|---|
| People | the gallery: named people (no picture, by task 35 Part D's rule) and unnamed ones with the crop from when each was first seen, and a box to name them (`enrolled_by = console`, through the enrolment tool's own writer) |
| Speakers | voice turns with a diarizer tag, each with a box to name that turn's voice (`POST /api/speakers/{id}/relabel` with the whole `<epoch>:<turn>:<tag>` key, never the bare tag), and the names given so far |
| Voice | the four speech knobs, and a clone form drawn only when `/api/health` carries `voice_clone` (the brain forwards the clip to gx10-2's `POST /voices`; the voice is spoken after gx10-2 restarts its speech unit) |
| Hearing | the built-in hearing fixes (read-only) and a console table the brain applies after them |
| Danger | a new conversation, restarting the robot app (the daemon's two-call way back), and the memory wipe (dry run, typed phrase, backup, done by a detached process; RYAN-DECISIONS 23) |
