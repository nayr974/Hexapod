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

`REWRITE-PLAN.md` 6.5's order, Phase 2's scope:

| # | view | routes |
|---|---|---|
| 1 | Overview | `GET /api/health`, `GET /api/runs`, `GET /api/state/knobs/robot.volume`, `POST /api/robot/{start,stop,restart,volume,mute,unmute}` |
| 2 | Live | `GET /api/events` (SSE), `GET /api/turns`, `GET /api/runs`, `GET /api/ledger?source=gateway` |
| 2b | Prompt | *(task 98)* `GET /api/prompt`, `GET /api/prompt/latest`, `GET /api/prompt/{prompt_id}` — the whole context the robot was fed, turn by turn: the system message split into its blocks with the seal drawn, the tail, and the Scene line beside the whole scene gist. The source is an in-memory ring in the assembler; **nothing about a prompt is persisted anywhere** |
| 3 | Ledgers | `GET /api/runs`, `GET /api/jobs`, `GET /api/ledger` |
| 4 | Knobs | `GET /api/knobs`, `PUT /api/knobs/{name}` |
| 5 | Health | `GET /api/health` |
| — | Not yet | the Phase 7 routes, named and not called |

Galleries, enrollment, voice-clone management, STT substitutions, robot
control beyond start/stop/volume/mute, and the perception views are Phase 7:
the "Not yet" tab lists them with the route each will use.

The table above is Phase 2's scope and has never been extended: the mind's
history views (Affect, Route, Nights, Speech — task 23) and the perception
views (Room, Faults — task 33 Part C) are in the bundle and not in it.
`tests/contract/test_console_spa.py:VIEW_IDS` is the list that is kept true,
because a test asserts it against the file.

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
| `#/<domain>/<page>` | a child page: the map as the way back, the sibling pages, the section in full with its raw JSON, and where one exists the full page (Room, Faults, Affect, Route, Prompt, Live, Speech, Nights) |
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
| Voice | the four speech knobs; cloning is explained, not offered (the clone route writes on the brain's box and the speech engine is on gx10-2) |
| Hearing | the built-in hearing fixes (read-only) and a console table the brain applies after them |
| Danger | a new conversation, restarting the robot app (the daemon's two-call way back), and the memory wipe (dry run, typed phrase, backup, done by a detached process; RYAN-DECISIONS 23) |
