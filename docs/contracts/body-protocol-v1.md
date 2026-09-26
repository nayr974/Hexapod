# Contract: body protocol v1 (brain to Reachy CM4, the `/robot` WebSocket)

Extracted from RRRobot at commit `fae7481` (2026-07-10). Every field and rule
below cites the line that emits, parses or enforces it. Paths are relative to
the RRRobot repo. Brain side is `brain/reachyd/`; Pi side is `robot/src/rrrobot/`.
`REWRITE-PLAN.md` 5.1 carries this protocol as version 1 unchanged so the
existing Pi app talks to the new brain on day one; `REWRITE-PLAN.md` 6.1 names
the run state machine the frames report. Nothing here is invented; where the
code is ambiguous the "Ambiguities and unknowns" section says so.

Note on the file list given for this extraction: `brain/reachyd/web/server.py`
is a one-line docstring stub (`web/server.py:1`), and `brain/reachyd/web/state.py`
is the console's read-only state-file views (`web/state.py:1-8`) and touches no
frame. The `/robot` handler lives in `brain/reachyd/app.py`; the frame emitters
are in `turn/engine.py`, `turn/hub.py`, `turn/prosody.py`, `turn/rest.py`,
`main.py` and `app.py`. `turn/session.py` is the sqlite store, not a socket
session (`turn/session.py:1-6`).

## 1. Purpose and endpoint

The socket carries one conversation session between the brain (server) and
the body (client). The body sends utterances, aborts, overheard cross-talk and
speaker-binding votes. The brain streams the reply as incremental text
fragments plus a terminal state, and pushes ambient state (mood, mic mute,
beeps, rest) the body must converge to.

| item | value | source |
|---|---|---|
| Path | `/robot` (FastAPI `@app.websocket`) | `app.py:340-341` |
| Wire format | one JSON object per WebSocket text message, both directions; frame type in the `type` field | `app.py:385-387`, `brain_bridge.py:160,213,248` |
| Session selector | query `?session=<id>`, default `"reachy"` | `app.py:33`, `app.py:346` |
| Auth | if the brain is configured with a token, the client must present it as `?token=<t>` or header `Authorization: Bearer <t>`; with no token configured every connection is accepted | `app.py:197-201` |
| Unauthorized | the server accepts the socket, then closes it with code `4401` and returns; no frame is sent | `app.py:342-345`, `tests/golden/test_ws.py:139-145` |
| How the Pi finds the brain | env `REACHYD_URL`, default `ws://localhost:18792/robot`; env `REACHYD_TOKEN`, default unset | `robot/src/rrrobot/config.py:100-103`, `main.py:255-262` (robot) |
| Pi auth method | header only (`Authorization: Bearer`), never the query string; needs `websockets>=14` for `additional_headers` | `brain_bridge.py:108-114`, `robot/pyproject.toml:42` |
| Pi session | the Pi never sets `?session=`; its local `session_key` `"reachy"` is not sent | `brain_bridge.py:62-66,104-105` |

Other surfaces share the same hub and therefore the same frames: the web
console over SSE `GET /web/events` (`app.py:459-478`) and `POST /web/message`
(`app.py:438-444`) inject turns into the same session, and `POST /v1/wake`
(`app.py:480-497`) starts autonomous turns. The body therefore receives frames
for runs it did not start. Those HTTP routes are not part of this contract
except where they cause frames on `/robot`.

## 2. Connection lifecycle

### 2.1 Connect

1. Server accepts, checks auth (section 1).
2. Server registers a hub client of kind `"robot"` with id `"robot-" + 8 hex`
   in the requested session (`app.py:348`, `hub.py:60-65`). The client's queue
   is bounded at 256 frames (`hub.py:20`).
3. Server queues the converge frames, in this order, before it starts the pump
   so they precede anything else (`app.py:349-373`, asserted at
   `tests/golden/test_ws.py:51-55`):
   1. `mood` (only if a workspace is configured, `REACHYD_MOODPUSH` is not
      `0`/`false`/`off`, and `state/mood.json` is younger than 35 minutes;
      otherwise nothing) (`app.py:354-358`, `prosody.py:29,40-41,51-55`)
   2. `mute` (always) (`app.py:362`)
   3. `beeps` (always) (`app.py:368`)
   4. `rest` (if the rest tracker exists; `event` is `null`) (`app.py:370-373`,
      `rest.py:226-233`)
4. Server starts the pump task that drains the client's queue to the socket
   in FIFO order (`app.py:375-382`, `hub.py:137-143`) and enters the receive
   loop (`app.py:384-427`).

The Pi treats `mute`, `beeps` and `rest` as absolute state on every connect;
the brain re-pushes them precisely so a Pi that rebooted, or a brain that
restarted, converges in both directions (`app.py:359-373`).

### 2.2 Receive loop (brain)

Each inbound message is parsed with `receive_json`, the client's
`last_recv_at` is stamped, and the frame is dispatched on `type`
(`app.py:385-387`, `hub.py:48`). Unknown `type` values fall through with no
effect and no reply (`app.py:388-433` has no `else`). Every field is read with
`.get`, so extra fields are ignored and missing fields take the defaults given
per frame below.

### 2.3 Disconnect

On `WebSocketDisconnect` the handler unregisters the client (which pushes a
close sentinel into its queue), cancels the pump and joins it
(`app.py:428-433`, `hub.py:67-76`). Frames broadcast while no robot client is
registered are not queued anywhere; there is no replay. A reconnecting Pi gets
only the section 2.1 converge frames. Any run that was streaming when the
socket dropped continues on the brain (its terminal `run_state` goes to
whatever clients remain), so a reconnected Pi may never see that run's end.

### 2.4 Reconnect (Pi)

The Pi reader task ends on any socket error, marks the transport disconnected,
fails every pending `chat.send` ack with a connection error, clears its per-run
delta accumulators, and starts a reconnect loop with delay 1 s doubling to a
30 s cap until a connect succeeds or shutdown is requested
(`brain_bridge.py:52-53,209-245`). Nothing is resent after reconnect.

### 2.5 Keepalive

The protocol defines no application-level ping. The brain has no WebSocket
ping code on `/robot` (`app.py:340-433`). The Pi uses the `websockets`
library's default connection settings (`brain_bridge.py:110-114`), whose
built-in ping behaviour is a library default the code does not set; see
section 5.

### 2.6 Backpressure

Broadcast is fire-and-forget per client (`hub.py:98-127`). If the robot
client's queue is full, the frame is dropped for that client, the client's
overflow latch is set once per run, and the engine aborts the active run with
reason `"robot-overflow"` (`hub.py:114-122`, `engine.py:1385-1389`). The latch
resets at the start of each run (`hub.py:129-134`, `engine.py:809`). A
`run_state` frame is the exception: on a full queue the hub evicts the oldest
queued frames until it fits, so the terminal always reaches the robot
(`hub.py:25-33,107,115-118`).

## 3. Frames, body to brain

All four are parsed at `app.py:388-433`; all four are built at
`brain_bridge.py:141-197`. Parsers use `.get`, so the effective rule for
every inbound frame is: `type` is required for dispatch, every other field is
optional with the default shown, and unknown fields are ignored.

### 3.1 `chat.send`

Direction: Pi to brain. Sent when the Pi has a committed final transcript to
turn into a reply (`audio_coordinator.py:1707-1710`).

| field | type | required | default on brain | meaning | source |
|---|---|---|---|---|---|
| `type` | `"chat.send"` | yes | | | `app.py:388`, `brain_bridge.py:148` |
| `text` | string | no | `""` | the utterance; persisted as the user turn | `app.py:390`, `engine.py:1000-1027` |
| `speaker` | string or null | no | `null` | diarizer speaker tag, e.g. `speaker_3` | `app.py:390`, `brain_bridge.py:149` |
| `speaker_epoch` | string or null | no | `null` | diarizer instance id; changes on a diarizer reset | `app.py:391`, `engine.py:247` |
| `client_msg_id` | string | no | `null` | correlation id echoed in `user_message_ack`; the Pi always sends a 32-hex uuid | `app.py:391`, `brain_bridge.py:145,150` |
| `system_context` | string | no | `null` | model-visible per-turn directive; never persisted | `app.py:395`, `engine.py:250`, `brain_bridge.py:155-156` |
| `supersedes_run_id` | string | no | `null` | same-speaker merge: revise that run's user row in place | `app.py:396`, `engine.py:1000-1027`, `brain_bridge.py:157-158` |

`system_context` is **carried**; how it reaches the model is the brain's
business (task 10 Part A.1: merged into the leading system message as a
delimited final section, `--- system_context ---`, never a second `system`
turn -- Qwen3's chat template answers HTTP 400 "System message must be at the
beginning", which cost two live turns in task 09 Part D.5). The Hexapod brain
merges it in `brain/src/brain/context/assembly.py` (`ContextAssembler.build`,
`apply_system_context`) and charges it to the 500-token tail budget; the field
on the wire is unchanged, so the Pi needs no edit.
`docs/results/10-turn-latency-and-hardening.md` A1 and
`bench/10/partA/01-system-context-live.txt` carry the live proof against Tier
A.

Brain behaviour: `engine.submit` with `trigger="voice"`, `via="voice"`
(`app.py:389-396`). Voice turns pass three gates first: voice-presence, rest
name-gate, floor gate (`engine.py:751-763`). A gate that drops the turn returns
admission `dropped` and the brain immediately sends `user_message_ack` with
`run_id: null` and no further frames; an EMPTY `text` (nothing at all, by
`is_empty_final`) is dropped the same way from every submitter, whatever
the session's phase (amended 2026-09-26, task 111: until then an empty final into
a quiet session bought a run, because the idle branch never asked the
route and `NEW` had meant both "new run" and "drop") (`app.py:397-407`, `engine.py:238`,
`tests/golden/test_ws.py:78-97`). Otherwise admission is one of `run_now`,
`preempt` (a lower-priority autonomous run is aborted with reason `"preempt"`
first), `queued` (a voice run is active; this turn waits in the depth-1 slot)
or `coalesced` (the slot was already occupied by a queued voice turn younger
than 30 s; texts are joined with `" / "` and capped at 800 chars)
(`engine.py:41-42,233-238,728-748,751-790`). Voice priority is 100, so
`busy` never applies to `chat.send` (`engine.py:48,743-748`).

Reply frames for an admitted run: `user_message_ack`, then `user_message`
(if `text` is non-empty), then zero or more `assistant_delta`, then exactly one
`run_state` (`engine.py:1029-1040,1283-1290,1505-1506`).

Pi behaviour: waits up to 30 s for the ack, keyed by `client_msg_id`
(`brain_bridge.py:145-168,431-433`). A null `run_id` in the ack means "dropped,
no reply coming"; the Pi returns to idle without sounds
(`audio_coordinator.py:1740-1747`).

Example:

```json
{"type": "chat.send", "text": "hello there reachy", "speaker": "speaker_0",
 "speaker_epoch": "aosc-7f3a", "client_msg_id": "9b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e",
 "system_context": "[Body: standing, facing the door]"}
```

### 3.2 `chat.abort`

Direction: Pi to brain. Sent when the Pi cancels an in-flight reply: barge-in,
supersede, or a late ack for a turn it already superseded
(`audio_coordinator.py:1630-1648,1722-1731`).

| field | type | required | default on brain | meaning | source |
|---|---|---|---|---|---|
| `type` | `"chat.abort"` | yes | | | `app.py:419`, `brain_bridge.py:170` |
| `run_id` | string | no | the session's active run, if any | run to abort | `app.py:420`, `app.py:1607-1609` |
| `reason` | string | no | `"user"` | recorded on the terminal frame and in the store; `"superseded-merge"` suppresses the half-reply assistant row | `app.py:421-425`, `engine.py:1472-1477`, `brain_bridge.py:171-175` |

Brain behaviour: `engine.abort` is idempotent; a run id that is not the
session's active, non-terminal run does nothing and sends nothing
(`engine.py:1367-1373`). On a live run it bumps the session generation, closes
the provider stream, cancels the consumer, finalizes with state `aborted` and
promotes the queued turn if any (`engine.py:1374-1383`). The only reply is
that run's terminal `run_state`.

Example: `{"type": "chat.abort", "run_id": "r3f9a1c2d4e5b", "reason": "superseded-merge"}`

### 3.3 `chat.overheard`

Direction: Pi to brain. Sent when a different speaker talked, without the
wake name, while a reply was in flight (`audio_coordinator.py:1782-1784`).

| field | type | required | default on brain | meaning | source |
|---|---|---|---|---|---|
| `type` | `"chat.overheard"` | yes | | | `app.py:426`, `brain_bridge.py:183` |
| `text` | string | no | `""` | the overheard line; empty or whitespace is discarded | `app.py:431`, `engine.py:1412-1413` |
| `speaker` | string or null | no | `null` | | `app.py:431` |
| `speaker_epoch` | string or null | no | `null` | accepted, not used | `app.py:432`, `engine.py:1404-1405` |

Brain behaviour: appended to the overheard ring and `state/overheard.jsonl`;
no run, no ack, no reply frame; exceptions are swallowed (`app.py:427-433`,
`engine.py:1391-1420`).

Example: `{"type": "chat.overheard", "text": "did you feed the cat", "speaker": "speaker_1", "speaker_epoch": "aosc-7f3a"}`

### 3.4 `chat.bind`

Direction: Pi to brain. A vote that a diarizer speaker tag is a named person
(`robot/src/rrrobot/main.py:560`, `brain_bridge.py:442-456`).

| field | type | required | default on brain | meaning | source |
|---|---|---|---|---|---|
| `type` | `"chat.bind"` | yes | | | `app.py:409`, `brain_bridge.py:191` |
| `speaker` | string | yes (non-empty, else the frame is ignored) | | diarizer tag | `app.py:412-413` |
| `label` | string | yes (non-empty, else ignored) | | person name | `app.py:412-413` |
| `confidence` | number | no | `1.0`; unparseable values also become `1.0` | | `app.py:414-417`, `brain_bridge.py:192` |
| `session_id` | string | no | the socket's session | session the binding applies to | `app.py:418-419`, `brain_bridge.py:193-194` |
| `speaker_epoch` | string | no (**added task 34 Part C**) | resolved from `turns` | the diarizer instance the tag belongs to, as `chat.send` carries it | `brain/turn/engine.py` `bind_speaker` |

Brain behaviour: persists the binding, then broadcasts `speaker_relabel` to
every client in that session (`engine.py:1534-1558`). No ack.

**The binding is keyed on the pair `<speaker_epoch>:<speaker_N>`** (task 34
Part C; `docs/contracts/store.md`, `speaker_bindings`). The diarizer's ids are
positional and session-local -- `speaker_1` is "the first voice on this socket"
and the brain rotates its STT socket every 30 minutes -- so the tag alone names
a different person within the hour. **The deployed Pi does not send
`speaker_epoch`** and is not required to: the field is optional here (the
frame's `additionalProperties` is true, so this is an addition and not a
break), and when it is absent the brain resolves the epoch from the newest
`turns` row of that session carrying the tag, which is its own record of which
socket the tag was minted on. A vote with no epoch and no such turn is
**ignored and nothing is written**, and the brain logs a warning saying so: a
bare-tag key is a binding that relabels whoever speaks first on the next
socket, and writing one is worse than writing none.

`speaker_relabel` (4.10) still carries the **raw tag**. The epoch is the
store's key and never the wire's.

Example: `{"type": "chat.bind", "speaker": "speaker_0", "label": "ryan", "confidence": 0.9}`

## 4. Frames, brain to body

Every frame here goes through `hub.broadcast`, which delivers to all clients
of the session, robot and web alike (`hub.py:98-127`). The Pi parser reads
each field with `.get` and ignores unknown types (`brain_bridge.py:247-335`),
so extra fields are tolerated in both directions.

### 4.1 `user_message_ack`

When: for an admitted turn, after the user turn is persisted and before any
delta (`engine.py:1000-1030`); for a gate-dropped or EMPTY `chat.send`,
immediately, with `run_id: null` (`app.py:397-407`; the empty case since
2026-09-26, task 111).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"user_message_ack"` | yes | | `engine.py:1029` |
| `client_msg_id` | string or null | yes | echo of the `chat.send` field; null if the sender gave none or the turn came from the web without one | `engine.py:1030`, `app.py:407` |
| `run_id` | string or null | yes | `"r" + 12 hex` for an admitted run; null when dropped | `engine.py:330-331`, `app.py:407` |

Pi: resolves the pending send future with `run_id` (`brain_bridge.py:249-253`).

Examples: `{"type": "user_message_ack", "client_msg_id": "m1", "run_id": "r3f9a1c2d4e5b"}`
and `{"type": "user_message_ack", "client_msg_id": "m1", "run_id": null}`.

### 4.2 `user_message`

When: right after the ack, only if the turn text is non-empty; for every run
in the session, including web and autonomous ones (`engine.py:1031-1040`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"user_message"` | yes | | `engine.py:1037` |
| `run_id` | string | yes | | `engine.py:1037` |
| `text` | string | yes | the persisted user text | `engine.py:1037` |
| `speaker` | string or null | yes | raw diarizer tag | `engine.py:1038` |
| `label` | string or null | yes | bound name for that speaker, else the speaker tag, else null | `engine.py:981,1038`, `session.py:305-308` |
| `seq` | integer or null | yes | store sequence of the user row; a supersede-merge re-sends the same `seq` with longer text | `engine.py:1009-1028,1038` |
| `via` | string or null | yes | `"voice"`, `"web"`, or null for autonomous turns | `engine.py:1039`, `app.py:390,441` |
| `trigger` | string | yes | `voice`, `web`, `presence`, `inner_voice`, `proactive`, `ritual`, `iv_proposal`, `iv_proposal_deliver` | `engine.py:48,1039` |
| `client_msg_id` | string or null | yes | | `engine.py:1040` |

Pi: ignored (`brain_bridge.py:335`). Web: `web2/app/chat.js:118-136`.

Example: `{"type": "user_message", "run_id": "r3f9a1c2d4e5b", "text": "hello there reachy", "speaker": "speaker_0", "label": "ryan", "seq": 41, "via": "voice", "trigger": "voice", "client_msg_id": "m1"}`

### 4.3 `assistant_delta`

When: once per emitted text fragment of a run, through the single chokepoint
(`engine.py:1283-1290`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"assistant_delta"` | yes | | `engine.py:1287` |
| `run_id` | string | yes | | `engine.py:1287` |
| `seq` | integer | yes | starts at 0 per run, +1 per delta | `engine.py:1287-1288`, `tests/golden/test_ws.py:59` |
| `text` | string | yes | the increment only, never cumulative | `engine.py:1287`, `tests/golden/test_ws.py:58` |

The text may carry inline body tags such as `[EMOTION:happy]`
(`tests/golden/test_ws.py:40,58`); the Pi parses those. A silent run emits no
deltas at all (`engine.py:1295-1301`, `tests/golden/test_ws.py:63-75`).

Pi: appends into a per-run cumulative buffer and feeds the speech router
(`brain_bridge.py:254-260`).

Example: `{"type": "assistant_delta", "run_id": "r3f9a1c2d4e5b", "seq": 0, "text": "[EMOTION:happy] Hi "}`

### 4.4 `tool_call`

When: as each provider tool call is observed, before it executes
(`engine.py:1195-1213`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"tool_call"` | yes | | `engine.py:1212` |
| `run_id` | string | yes | | `engine.py:1213` |
| `name` | string | yes | tool name, `""` if unknown | `engine.py:1209,1213` |
| `args` | string | yes | one-line `k=v` preview, cut at 80 chars plus `…`; `""` when no input. Not JSON. | `engine.py:1210,1697-1706` |

Pi: fires a sync hook with `name` only (`brain_bridge.py:266-275`).

Example: `{"type": "tool_call", "run_id": "r3f9a1c2d4e5b", "name": "camera_look", "args": "direction=\"left\""}`

### 4.5 `run_state`

When: exactly once per run, at finalize (`engine.py:1505-1506`), and once for
a queued turn dropped by the 30 s age cap when it is promoted
(`engine.py:1521-1531`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"run_state"` | yes | | `engine.py:1505` |
| `run_id` | string | yes | | `engine.py:1505` |
| `state` | string | yes | on the wire only the terminals: `final`, `silent`, `aborted`, `error`. The enum also has `pending` and `streaming` (`engine.py:221-230`) but no code broadcasts them. | `engine.py:230,1506,1530` |
| `reason` | string | yes | `""` when none. Observed values: `user` (default for `chat.abort`), any string the Pi put in `chat.abort.reason` such as `superseded-merge`, `preempt`, `reset`, `daily-reset`, `stall-timeout`, `robot-overflow`, `queue-age-cap`, `drive-crash`, or the provider error text on `error` | `app.py:425`, `engine.py:785,834,846,1389,1503-1504,1531,1567,1583` |

Pi: maps `silent` to its internal `final` with empty content, `aborted` and
`error` pass through; the cumulative buffer for the run is dropped
(`brain_bridge.py:51,261-265`). On `error` with nothing yet spoken the Pi
voices a canned fallback line (`speech_router.py:253-264`).

Examples: `{"type": "run_state", "run_id": "r3f9a1c2d4e5b", "state": "final", "reason": ""}`,
`{"type": "run_state", "run_id": "r3f9a1c2d4e5b", "state": "aborted", "reason": "superseded-merge"}`.

### 4.6 `mood`

When: on connect if fresh (section 2.1), and whenever `state/mood.json`'s
mtime changes, polled every 30 s, while some client is connected
(`app.py:354-358`, `main.py:77-99`). Suppressed entirely by
`REACHYD_MOODPUSH=0|false|off` (`prosody.py:51-55`). Not sent when the file is
older than 35 minutes or unreadable (`prosody.py:29,36-44,62-64`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"mood"` | yes | | `prosody.py:79` |
| `dominant` | string or null | yes | one of `excited`, `happy`, `surprised`, `curious`, `affectionate`, `sad`, `sleepy`, `thinking`, `focused`, `confused`, `angry`; null clears any held pose | `prosody.py:24-27,66-73,79` |
| `intensity` | number | yes | 0.0 to 1.0, 3 decimals | `prosody.py:80` |
| `valence` | number | yes | 3 decimals, 0.0 if unparseable | `prosody.py:74-78,81` |
| `arousal` | number | yes | 3 decimals, 0.0 if unparseable | `prosody.py:74-78,81` |

Pi: hook with `(dominant or None, float(intensity))`; `valence` and `arousal`
are not read (`brain_bridge.py:276-291`).

Example: `{"type": "mood", "dominant": "curious", "intensity": 0.62, "valence": 0.31, "arousal": 0.44}`

### 4.7 `mute`

When: on every connect, and on `POST /web/robot/mute` (`app.py:362,1303`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"mute"` | yes | | `app.py:362` |
| `muted` | boolean | yes | desired mic-mute state | `app.py:362,1303` |

Pi: `bool(f.get("muted"))`, so a missing field reads as unmuted
(`brain_bridge.py:292-302`).

Example: `{"type": "mute", "muted": false}`

### 4.8 `beeps`

When: on every connect, and when the `robot_beeps_enabled` knob is set via
`POST /web/knobs` (`app.py:368,1232-1237`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"beeps"` | yes | | `app.py:368` |
| `enabled` | boolean | yes | whether non-speech sound effects are allowed | `app.py:368,1237` |

Pi: `bool(f.get("enabled", True))`, so a missing field reads as enabled
(`brain_bridge.py:303-316`).

Example: `{"type": "beeps", "enabled": true}`

### 4.9 `rest`

When: on every connect (event `null`) (`app.py:370-373`, `rest.py:226-233`);
then change-gated from the engine's rest hooks and a 20 s watcher: emitted
when an event is pending, when `resting` flips, or when depth moved by 0.05
or more since the last emit; while `depth > 0` or resting, an unchanged state
is still re-sent about every 60 s as a keepalive (`rest.py:43,235-256`,
`engine.py:515-527`, `main.py:101-116`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"rest"` | yes | | `rest.py:232,254` |
| `depth` | number | yes | 0.0 (awake) to 1.0 (fully at rest), 2 decimals | `rest.py:207-214,228,241,254` |
| `resting` | boolean | yes | hysteresis-gated resting flag | `rest.py:232,254` |
| `event` | string or null | yes | `wake`, `stir`, `surface`, `settle`, or null for a pure state push | `rest.py:164,179,189,195,233,255` |
| `reason` | string | yes | free text naming the cause of the event; `""` when `event` is null. Observed: `name`, `voice`, `web`, `presence`, `spoke`, `speech`, `overheard`, trigger names | `rest.py:233,255`, `engine.py:505-508,717,764-775,1493-1500` |

Pi: hook with `(clamp(depth), bool(resting), event or None, str(reason))`; a
malformed frame reads as awake (`brain_bridge.py:317-334`). The Pi docstring
lists only `stir` and `wake` as events (`brain_bridge.py:91-94`); `surface`
and `settle` are passed through as strings.

Example: `{"type": "rest", "depth": 0.35, "resting": false, "event": "stir", "reason": "overheard"}`

### 4.10 `speaker_relabel`

When: after a `chat.bind` vote is persisted (`engine.py:1549-1558`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"speaker_relabel"` | yes | | `engine.py:1556` |
| `speaker` | string | yes | the raw tag that was bound | `engine.py:1556` |
| `label` | string | yes | the name | `engine.py:1557` |
| `seq_floor` | integer | yes | first store seq this binding applies to | `engine.py:1545-1546,1557`, `session.py:277-278` |

Pi: ignored (`brain_bridge.py:335`). Web: `web2/app/chat.js:137-148`.

Example: `{"type": "speaker_relabel", "speaker": "speaker_0", "label": "ryan", "seq_floor": 37}`

### 4.11 `session_reset`

When: on `POST /web/reset`, after the active run is aborted with reason
`reset` and the day's turns are hard-deleted (`app.py:446-450`,
`engine.py:1560-1573`). Not sent by the 04:00 daily reset
(`engine.py:1576-1588` has no broadcast).

| field | type | always present | source |
|---|---|---|---|
| `type` | `"session_reset"` | yes | `engine.py:1571` |

No other fields. Pi: ignored. Web clears its log (`web2/app/chat.js:116`).

Example: `{"type": "session_reset"}`

### 4.12 `wake`

When: on `POST /v1/wake`, before the autonomous turn runs, so a chip lands
above any bubble it produces (`app.py:480-487`).

| field | type | always present | values | source |
|---|---|---|---|---|
| `type` | `"wake"` | yes | | `app.py:486` |
| `kind` | string | yes | `presence`, `inner_voice`, `proactive`, `ritual` per the request model; default `proactive` | `app.py:36-38`, `turn/wake.py:30` |
| `source` | string | yes | free text, default `""` | `app.py:39,487` |

Pi: ignored. Web: `web2/app/chat.js:149`.

Example: `{"type": "wake", "kind": "proactive", "source": "proactive_cadence"}`

### 4.13 Frames found beyond the planned list

None reach `/robot`. Two frames exist in the same protocol family but are sent
with `hub.broadcast_web`, which skips every client whose kind is not `"web"`
(`hub.py:85-96`):

- `inner_voice` `{type, run_id, text}`: the model's private reasoning on a
  structured wake turn (`engine.py:1320-1321,1359-1360`). Not in the planned
  list; web-only; never on `/robot`.
- `iv_proposal` `{type, run_id, proposal, self_effects, proposal_id}`
  (`engine.py:1322-1325`). Not in the planned list; web-only; never on `/robot`.

A reimplementation of the brain must keep them off the robot socket; a
reimplementation of the body must still ignore unknown types.

## 5. Invariants

Each with the line that enforces it.

1. **Exactly one terminal `run_state` per run.** `_finalize` is guarded by
   `run._finalized` and is the only place a normal terminal is broadcast
   (`engine.py:1430-1434,1505-1506`). The stall watchdog forces an abort after
   120 s without a terminal (`engine.py:44,837-846`); a crash in the drive task
   forces `error` with reason `drive-crash` (`engine.py:815-835`). The hub
   guarantees delivery of `run_state` to the robot even on overflow
   (`hub.py:107,115-118`; `tests/golden/test_backpressure.py:68-76`). A
   gate-dropped or empty `chat.send` has no run and therefore no `run_state`;
   its null-`run_id` ack is the only frame (`app.py:397-407`).
2. **Terminal states on the wire are `final`, `silent`, `aborted`, `error`.**
   Only members of `TERMINAL` are ever passed to `_finalize`
   (`engine.py:230,1145-1184,1367-1383,1521-1531`). The plan's `PENDING` and
   `STREAMING` are engine-internal (`engine.py:221-228,290-298`).
3. **Deltas are incremental, `seq` starts at 0 and increments by one per
   run.** `engine.py:1287-1288`; `tests/golden/test_ws.py:57-59`. The Pi
   rebuilds the cumulative text itself (`brain_bridge.py:254-260`).
4. **A `silent` run has zero deltas.** `engine.py:1295-1301`;
   `tests/golden/test_ws.py:63-75`.
5. **Abort is authoritative.** `abort` increments the session generation
   before anything else (`engine.py:1374`); the single emit chokepoint drops
   any delta whose run generation is stale or whose run is terminal
   (`engine.py:1283-1286`); the stream loop also exits on a stale generation
   (`engine.py:1193-1194`). So after a run's `run_state` no `assistant_delta`
   for that `run_id` is ever sent. The Pi nevertheless still filters deltas of
   runs it aborted by `run_id` (`audio_coordinator.py:350-356,758-766`).
6. **Ordering within a connection is FIFO.** One bounded queue per client and
   one pump task (`hub.py:41,60-65,137-143`; `app.py:375-382`). Within a run
   the emit order is persist, `user_message_ack`, `user_message`,
   `assistant_delta`*, `run_state` (`engine.py:966-1040,1505`). The ack is
   sent before any delta of that run (`engine.py:1029` precedes the stream at
   `engine.py:1195`). Connect-time converge frames precede all turn frames
   (`app.py:349-382`).
7. **Single-flight per session with a depth-1 queue.** One active run and at
   most one queued turn; a second queued voice turn coalesces into the first
   if the first is 30 s old or less (`engine.py:41,728-748`). A queued turn
   older than 30 s at promotion is dropped with `run_state aborted`, reason
   `queue-age-cap` (`engine.py:1510-1531`). Coalesced text is capped at 800
   chars (`engine.py:42,389`).
8. **Priority preemption.** A voice or web turn (priority 100) arriving while
   an autonomous run (priority 15 to 40) is active aborts it with reason
   `preempt` and then runs (`engine.py:48,738-739,783-786`).
9. **Robot overflow aborts the run.** `hub.py:20,114-127`;
   `engine.py:1385-1389`; `tests/golden/test_backpressure.py:67-83`.
10. **`mute`, `beeps` and `rest` are absolute state and are re-pushed on every
    connect.** `app.py:359-373`. The Pi may overwrite its local state from each
    of these frames without reconciliation.
11. **The body will see runs it did not start.** Web and wake turns broadcast
    to the same session (`engine.py:1029-1040,1290,1505`), so the Pi keys
    every run frame on `run_id` and treats unknown runs as proactive speech
    (`speech_router.py:45-51`).
12. **Unknown frame types are ignored on both sides, unknown fields on every
    frame are ignored.** Brain: `app.py:388-433` (no `else`), all `.get`. Pi:
    `brain_bridge.py:247-335`.
13. **What the Pi may assume.** A `user_message_ack` with non-null `run_id`
    will be followed by exactly one `run_state` for that `run_id` on this
    connection, unless the connection drops (section 2.3) or the run is the
    victim of a queue-age-cap drop before any ack (see ambiguity 2). A
    `run_state` with `state: silent` or `aborted` means nothing more will be
    spoken for that run. A `run_state` with `state: error` and a non-empty
    `reason` carries the provider error text.

## 6. Ambiguities and unknowns

1. **`session_reset` is not sent on the 04:00 daily reset.** `reset_session`
   aborts the active run with reason `daily-reset` and rebuilds the session
   but broadcasts nothing (`engine.py:1576-1588`), while `/web/reset` does
   (`engine.py:1571`). Whether the body is meant to learn about the daily
   boundary is not settled by the code.
2. **A queued or coalesced `chat.send` can go un-acked.** The ack is emitted
   from `_drive`, which runs only when the turn is promoted
   (`engine.py:1029`). A queued turn dropped by the age cap gets a
   `run_state aborted` with a `run_id` the Pi has never seen and no ack
   (`engine.py:1521-1531`). A coalesce keeps only the incoming turn's
   `client_msg_id` (`engine.py:398`), so the earlier queued send's
   `client_msg_id` is never acked; the Pi times that send out after 30 s
   (`brain_bridge.py:161-164`). The plan's "exactly one terminal per run"
   holds, but "one ack per `chat.send`" does not.
3. **`chat.abort` cannot cancel a queued run.** `_session_of` finds a session
   by queued run id (`engine.py:1602-1605`) but `abort` only acts on the
   active run (`engine.py:1371-1373`), so an abort naming a queued run is a
   silent no-op and the queued turn still runs later.
4. **Malformed inbound JSON closes the connection.** The receive loop catches
   only `WebSocketDisconnect` (`app.py:428-429`); `receive_json` raising on a
   non-JSON text message propagates out of the handler. The exact close code
   the server then sends is decided by Starlette, not by this code.
5. **Keepalive is a library default, not a contract.** No ping is configured
   on either side (`app.py:340-433`, `brain_bridge.py:110-114`). The `websockets`
   client library sends pings by default, but the interval is not set in the
   code and is not asserted by any test.
6. **Session ids other than `"reachy"` are only partly supported.** The
   socket honours `?session=` (`app.py:346`) and turn frames use the socket's
   session, but `rest` frames (`engine.py:525`), mood pushes (`main.py:91`),
   the `mute` and `beeps` pushes from the console routes (`app.py:1237,1303`)
   and the wake chip's default (`app.py:43`) are hard-wired to `"reachy"`. A
   robot on another session would get the connect-time pushes but none of the
   later ones.
7. **`user_message_ack.client_msg_id` may be null for the robot's own turn**
   if the Pi omitted the field; the Pi always sends one (`brain_bridge.py:145`)
   so this path is unexercised. Turns injected from the web without a
   `client_msg_id` also produce a null-id ack on the robot socket, which the Pi
   cannot correlate and ignores (`brain_bridge.py:250-251`).
8. **`rest.reason` has no closed vocabulary.** It is whatever string the
   caller passed to `wake`, `stir`, `surface` or `settle` (`rest.py:157-195`),
   including trigger names. The observed set in section 4.9 is from reading
   call sites, not from a definition.
9. **`wake.kind` is not validated.** `WakeReq.kind` is a free string with a
   comment listing four values (`app.py:38`); `turn/wake.py:84-89` also
   mentions callers routing through `iv_proposal`. The schema lists the
   commented four as the intended set.
10. **The queued-turn `run_id` is minted before any frame mentions it**
    (`engine.py:745-747`), so a `run_state` reason `queue-age-cap` is the first
    and only frame for that id. A body that requires an ack before a terminal
    would mis-handle it.
11. **The stall watchdog produces `aborted`, not `error`.** `RUN_STALL_DECAY_S`
    is documented as "force-ERROR" (`engine.py:44,838`) but the code calls
    `abort(reason="stall-timeout")`, so the wire state is `aborted`
    (`engine.py:846`).
12. **Whether the robot's `assistant_delta.text` may contain the `SAY:`
    marker or reasoning is not fully settled from the emitter alone.** The
    structured path strips reasoning and emits only the spoken part
    (`engine.py:1336-1364`), and direct voice turns stream verbatim after the
    head-hold classify (`engine.py:1255-1281`), but the head-hold flush at
    finalize (`engine.py:1160-1163`) means a run can emit its first delta only
    at finalize time. The Pi must not assume the first delta arrives promptly.

## 7. Source index

| frame | direction | brain side | Pi side |
|---|---|---|---|
| `chat.send` | Pi to brain | parser `app.py:388-407`; submit `engine.py:751-790`; ack `engine.py:1029-1030` | emitter `brain_bridge.py:144-168`; caller `audio_coordinator.py:1707-1710` |
| `chat.abort` | Pi to brain | parser `app.py:419-425`; `engine.py:1367-1383`; active-run fallback `app.py:1607-1609` | emitter `brain_bridge.py:169-177`; caller `audio_coordinator.py:1630-1670` |
| `chat.overheard` | Pi to brain | parser `app.py:426-433`; `engine.py:1404-1420` | emitter `brain_bridge.py:178-187`; caller `audio_coordinator.py:1782-1784` |
| `chat.bind` | Pi to brain | parser `app.py:409-418`; `engine.py:1534-1558` | emitter `brain_bridge.py:188-196`; caller `main.py:560` (robot) |
| `user_message_ack` | brain to Pi | `engine.py:1029-1030`; null-run variant `app.py:404-407` | parser `brain_bridge.py:249-253`; null handling `audio_coordinator.py:1740-1747` |
| `user_message` | brain to Pi | `engine.py:1031-1040` | ignored `brain_bridge.py:335` |
| `assistant_delta` | brain to Pi | `engine.py:1283-1290` | parser `brain_bridge.py:254-260` |
| `tool_call` | brain to Pi | `engine.py:1209-1213`, `engine.py:1697-1706` | parser `brain_bridge.py:266-275` |
| `run_state` | brain to Pi | `engine.py:1505-1506`; age-cap `engine.py:1529-1531`; enum `engine.py:221-230` | parser `brain_bridge.py:51,261-265` |
| `mood` | brain to Pi | `prosody.py:58-81`; connect `app.py:354-358`; watcher `main.py:77-99` | parser `brain_bridge.py:276-291` |
| `mute` | brain to Pi | `app.py:362`, `app.py:1303` | parser `brain_bridge.py:292-302` |
| `beeps` | brain to Pi | `app.py:368`, `app.py:1237` | parser `brain_bridge.py:303-316` |
| `rest` | brain to Pi | `rest.py:226-256`; connect `app.py:370-373`; `engine.py:515-527`; watcher `main.py:101-116` | parser `brain_bridge.py:317-334` |
| `speaker_relabel` | brain to Pi | `engine.py:1556-1557` | ignored `brain_bridge.py:335` |
| `session_reset` | brain to Pi | `engine.py:1571` | ignored `brain_bridge.py:335` |
| `wake` | brain to Pi | `app.py:486-487` | ignored `brain_bridge.py:335` |
| `inner_voice` (web-only) | brain to web | `engine.py:1320-1321,1359-1360`; filter `hub.py:85-96` | never received |
| `iv_proposal` (web-only) | brain to web | `engine.py:1322-1325`; filter `hub.py:85-96` | never received |
| endpoint, auth, connect sequence | | `app.py:197-201,340-382` | `brain_bridge.py:57-121`, `config.py:100-103` |
| hub, queues, overflow | | `hub.py:20-21,98-134` | |
| reconnect | | | `brain_bridge.py:52-53,209-245` |
| golden tests | | `tests/golden/test_ws.py`, `tests/golden/test_backpressure.py` | `robot/tests/test_brain_bridge.py` |
