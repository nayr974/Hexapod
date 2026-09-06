# Contract: console API

`REWRITE-PLAN.md` 5.6 fixes the shape: one authenticated HTTP API plus one
server-sent event stream, both served by the brain, replacing the reachyd
`/web/*` routes, the FRS reverse proxy, the perception debug server and the
Cortex settings endpoints. The console SPA is the only intended client, but
the API is the contract, not the SPA.

## Transport and auth

- HTTP/1.1 and SSE on the brain's port (default 8080, loopback and the LAN
  address; never the Wi-Fi AP side without the token).
- One bearer token, `CONSOLE_TOKEN`, from the env file. Every request and the
  SSE connection carry it. There is one token name; the three the current
  surfaces use are retired.
- JSON bodies and responses; errors are `{ "error": { "code", "message",
  "detail" } }` with the HTTP status matching `code`.
- All timestamps UTC ISO 8601 with milliseconds.

## Read paths (state views)

Every store table (`docs/contracts/store.md`) is readable:

| method and path | returns |
|---|---|
| `GET /api/state/{table}?where=...&order=...&limit=...` | rows, via `Store.query`; `where` is a JSON object in the query string |
| `GET /api/state/{table}/{key}` | one keyed row |
| `GET /api/runs?since=&limit=` | the run ledger with gate decisions and timings |
| `GET /api/turns?session=&since=&limit=` | the transcript |
| `GET /api/jobs` | jobs with schedule, last run, after-guard state |
| `GET /api/ledger?source=&since=&limit=` | any ledger source |
| `GET /api/health` | brain, each engine's `/health`, store, perception socket, integrations' reachability, uptime, versions |

## Write paths

The knobs table is the only tuning write path.

| method and path | body | effect |
|---|---|---|
| `PUT /api/knobs/{name}` | `{ "value": ... }` | validated against `type`, `min`, `max`, `choices`; 422 with the bounds on failure; `restart_required` knobs return 202 and a note |
| `POST /api/robot/{action}` | `action` in `start`, `stop`, `deploy`, `volume`, `mute`, `unmute`; body per action (`volume`: `{ "level": 0..100 }`) | sends the matching body-protocol frame or systemd action; returns the resulting state |
| `POST /api/voice/clone` | multipart: `audio` (wav), `ref_text`, `name` | writes the reference under the TTS unit's voices directory, registers it in `voices.json`, returns the voice id; nothing is enabled until `PUT /api/knobs/tts.voice` |
| `PUT /api/voice/settings` | speed, volume, and the engine's documented per-request options | stored as knobs |
| `PUT /api/stt/substitutions` | the full substitution table | replaces the table; validated as a list of `[pattern, replacement]` |
| `POST /api/speakers/{id}/relabel` | `{ "name": ... }` | updates `speaker_bindings` and emits `speaker_relabel` on the body protocol |
| `POST /api/session/reset` | none | the 04:00 boundary, on demand |

Nothing writes to `turns`, `runs`, `tool_calls` or `ledger` through the API.

## Perception proxies

Read-only, proxied over the perception socket:

| path | returns |
|---|---|
| `GET /api/perception/frame?source=head|body` | the latest JPEG with detections drawn, and its timestamp |
| `GET /api/perception/room` | the room snapshot: entities in the map frame with confidence and last seen |
| `GET /api/perception/gallery?person=` | enrolled face gallery thumbnails |
| `POST /api/perception/enroll` | multipart image plus name; forwards to perception; returns the entity id |

## Event stream

`GET /api/events` is one SSE stream. Every event is `event: <name>` with a
JSON `data`. Names and payloads:

| event | payload | source |
|---|---|---|
| `run_state` | the body-protocol `run_state` frame | turn engine |
| `assistant_delta` | the body-protocol delta | turn engine |
| `turn` | a new `turns` row | store |
| `job` | a `jobs` row change | scheduler |
| `knob` | `{ name, value, writer }` | store |
| `health` | the health object when any component changes state | health monitor |
| `perception` | `{ kind: "presence" | "wake" | "gaze" , ... }` | perception |
| `integration` | `{ name, reachable, detail }` | integrations |
| `mood` | the body-protocol `mood` frame | mind |

The stream sends a `heartbeat` event every 15 s. Clients reconnect with
`Last-Event-ID`; the brain replays from an in-memory ring of the last 1,000
events, not from the store.

## Integration status (task 12 Part D)

`GET /api/health`'s `integrations` field, and the source of the `integration`
SSE event. The store holds the same truth as `state.integration.<name>`
(`docs/contracts/store.md`); this is its shape on the wire.

```json
{
  "credentials": {
    "path": "/home/ryan/.config/hexapod/integrations.env",
    "exists": false,
    "mode": null,
    "keys": {"HA_URL": false, "HA_TOKEN": false,
             "ROON_CORE": false, "BRIEFING_SOURCES": false}
  },
  "integrations": [
    {
      "name": "home_assistant",
      "reachable": false,
      "detail": "HA_URL, HA_TOKEN missing from /home/ryan/.config/hexapod/integrations.env",
      "since": "2026-09-06T15:38:39.879Z",
      "last_error": "credentials absent",
      "family": null,
      "registered": false,
      "probes": 1,
      "failures": 1,
      "next_probe_s": 10.0
    }
  ]
}
```

- `credentials` says which keys the env file supplied, by name, as booleans.
  **No value is ever rendered**, here or in any log line; a `keys` entry is
  `true` or `false` and nothing else.
- `last_error` and `detail` are sanitised before they are stored, so no
  response of this API can carry a token, a URL query or URL userinfo.
- `registered` is `reachable` and the family being non-null: it is the answer
  to "can the model call this right now", which is the question the console
  asks. `GET /api/health`'s `tools.families` is the same fact from the
  registry's side.
- `reachable: false` with `last_error: null` is an **absence**, not a failure:
  nothing is configured to be unreachable (the briefing with no sources).
- `reachable: null` is "not probed yet": the window between the brain starting
  and the first probe landing, a couple of seconds later. There is no
  `state.integration.<name>` row in that window either — an unprobed
  integration makes no claim and prints no Self line.
- The `integration` SSE event carries the first five fields (`name`,
  `reachable`, `detail`, `since`, `last_error`) and is emitted on a
  **transition**, not on every probe.
- `GET /api/jobs` shows one `integration_<name>` job per integration, plus
  `briefing_fetch`. The probe jobs are `quiet`: their `jobs` row is current,
  and they write no scheduler `ledger` history.

## Rules

1. The API never blocks the turn path: every handler reads the store or an
   in-memory snapshot; the only calls into the turn engine are `robot`
   actions and `session/reset`, and those enqueue.
2. Knob writes are the only way to tune at runtime; env changes need a
   restart and the health object says so.
3. No engine endpoint is exposed through the console; vLLM and the TTS
   container stay on loopback.
4. Every write is a `ledger` row with `source: console` and the client's
   remote address.

## Conformance tests (`tests/contract/test_console_api.py`)

- Every route in the tables above exists, requires the token, and returns
  the documented shape on a seeded store.
- A knob write outside bounds returns 422 with `min`, `max` or `choices`.
- The SSE stream delivers a `run_state` within 100 ms of the turn engine
  emitting one on a stub body connection, and replays after reconnect with
  `Last-Event-ID`.
- `robot/volume` with a level of 150 is rejected; with 40 it emits the body
  frame the body-protocol schema validates.
- The OpenAPI document generated from the app matches this file's route
  list; the test fails on any route present in one and not the other.
