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
