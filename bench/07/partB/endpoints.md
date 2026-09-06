# Task 07 Part B: the Pi's network surface, read from the RRRobot source

Source repo: `/home/ryan/Repos/RRRobot` (read only; nothing here was imported or
executed). All `file:line` below are relative to that repo root. Written
2026-09-06 by the GX10 session.

The question this file answers: from the GX10, what can be spoken to on the
Reachy Mini's CM4, on which port, and which of those requests would make the
robot move, speak, or change state. Everything in the "acting" column is
forbidden for this task.

## 0. Identity of the host

| Fact | Value | Source |
|---|---|---|
| mDNS / hostname | `reachy-mini.local` | `robot/start.bat:20`, `robot/stop.bat:32`, `robot/deploy_to_robot.bat:35`, `robot/apply_asoundrc_patch.bat:24`, `robot/README.md:199` |
| LAN address used by every current client | `10.0.0.43` | `robot/start_mac.sh:28`, `robot/stop_mac.sh:39`, `robot/robot_status_mac.sh:28`, `robot/robot_volume_mac.sh:20`, `robot/deploy_to_robot_mac.sh:43`, `AGENTS.md:58`, `brain/reachyd/config.py:102` |
| SSH user | `pollen` | `robot/start_mac.sh:29`, `robot/README.md:199` (`ssh pollen@reachy-mini.local`) |
| SSH key convention | `~/.ssh/reachy_robot`, override `RRROBOT_SSH_KEY` | `robot/deploy_to_robot_mac.sh:46` |
| App launched as | Pollen `reachy_mini_apps` entry point `rrrobot = rrrobot.main:RRRobotApp` under `reachy-mini-daemon` | `robot/pyproject.toml` `[project.entry-points."reachy_mini_apps"]`, `robot/src/rrrobot/main.py:1448`, `AGENTS.md:58` |

`10.0.0.43` is the address the whole existing stack is wired to; it is a
*documented default*, not an address Ryan has confirmed for today. It is the
first candidate to check against ARP/mDNS. **No SSH login is performed in this
task.**

## 1. Listening ports on the Pi

Three things listen on the CM4. Only the first two come from `robot/`; the
third is Pollen's SDK daemon, whose source is not in this repo.

| Port | Proto | Process | Present when | Source |
|---|---|---|---|---|
| 8765 | HTTP (stdlib `ThreadingHTTPServer`), bind `0.0.0.0` | rrrobot debug API | always, once the app is running | `robot/src/rrrobot/debug_api.py:466` (bind), `:127-128` (host/port defaults), `robot/src/rrrobot/main.py:1019-1026` (started unconditionally; port from `RRROBOT_DEBUG_API_PORT`, default `8765`) |
| 7860 | HTTP, bind `0.0.0.0` | Gradio UI | **only** when launched `rrrobot --gradio` | `robot/src/rrrobot/gradio_app.py:193`, gated at `robot/src/rrrobot/main.py:1504` |
| 8000 | HTTP | `reachy-mini-daemon` (Pollen SDK, `reachy_mini.daemon.app.main`) | always (systemd service on the Pi) | referenced at `robot/start_mac.sh:68`, `robot/stop_mac.sh:85`, `robot/robot_status_mac.sh:64`, `robot/robot_volume_mac.sh:54,59`, `robot/src/rrrobot/_camera_override.py:48`; daemon entry `robot/tools/camera_override/daemon_main.py:1052` |
| 22 | SSH | sshd | always | `robot/README.md:199` |

Notes that matter for probing:

- **8765 is unauthenticated.** `debug_api.py:17` — "LAN-only, no auth —
  intended for trusted local networks." The brain sends a bearer anyway,
  future-proofing (`brain/reachyd/tools/camera.py:5-6`), and the handler
  ignores it.
- **7860 will almost certainly not be listening.** The deployed robot runs
  through the SDK app entry point, not `main()`'s `--gradio` branch, and the
  two modes are mutually exclusive (`main.py:1504` vs `:1516`). Probe it, but
  expect connection refused; that is the correct result, not a failure.
- **8000's bind address is unknown from this repo.** Every reference reaches
  it as `http://localhost:8000/...` from *inside* an SSH session, so it may be
  bound to loopback only. A TCP connect from the GX10 is the cheapest way to
  find out and is itself harmless.
- **The Pi app exposes no WebSocket server.** Every WebSocket in `robot/` is
  an outbound client (section 3). So the brief's "WS connect + close" probe
  has no target on the Pi unless the SDK daemon serves one, which this repo
  cannot tell us. Recorded as such rather than guessed.

## 2. Port 8765 — the rrrobot debug API, route by route

Single handler, `do_GET` only (`debug_api.py:410`). There is no `do_POST`, so
any other method returns stdlib 501. Dispatch table is `debug_api.py:431-464`.

| Method | Path | Read-only? | Handler | What it does |
|---|---|---|---|---|
| GET | `/` | **read-only** | `debug_api.py:416-429` | Returns the endpoint list as JSON. Touches no robot state. |
| GET | `/emotion/status` | **read-only** | `debug_api.py:438-439` → `_serve_emotion_status`, `:334-373` | Snapshot: per-emotion intensity, alpha, half-life, which emotion is held, available emotion names, and the emotion-relevant channel positions. Pure read of `movement_manager.get_status()`. |
| GET | `/movement/status` | **read-only** | `debug_api.py:459-460` → `_serve_movement_status`, `:297-313` | Full JSON snapshot of the movement integrator: every channel's position/velocity. Pure read. |
| GET | `/commanded_pose.json` | **read-only** | `debug_api.py:453-458` | `movement_manager.get_commanded_pose()` plus a `ts`. Pure read. |
| GET | `/camera/latest.jpg` | **read-only** | `debug_api.py:451-452` → `_serve_camera_jpeg`, `:216-285` | Latest camera frame as `image/jpeg`. Serves the daemon's hardware-JPEG bytes when available, else software-encodes at quality 65. Carries an `ETag`; honours `If-None-Match` with a 304. 503 if the camera worker is down or has no frame. Does not move anything, but it *can* cost the CM4 CPU — see §4. |
| GET | `/audio/events?n=<count>` | **read-only** | `debug_api.py:461-462` → `_serve_audio_events`, `:315-332` | Tails `config.AMBIENT_EVENTS_PATH` (the ambient forwarder's heartbeat JSONL) and returns the last `n` rows, default 200. Read of a log file; no robot action. `n` is unbounded in the code. |
| GET | *(anything unmatched)* | **read-only** | `debug_api.py:463-464` | 404 JSON. |
| GET | `/emotion/<name>` | **ACTING — do not call** | `debug_api.py:440-441` → `_serve_emotion`, `:375-408` | Bumps the named emotion by `delta=MAX_INTENSITY` through `dispatch_tool_call("emotion", …)`. The robot visibly changes pose/antennas. |
| GET | `/emotion/<name>?hold=N` | **ACTING — do not call** | `debug_api.py:391-408`, worker `:51-105` | Clears all emotion state, then pins the emotion at max for N seconds with a background refresh thread. |
| GET | `/emotion/clear` | **ACTING — do not call** | `debug_api.py:435-437` → `_clear_emotions`, `:172-174` | Cancels any hold and wipes emotion state. It is a *write* to the robot's expressive state. |
| GET | `/look/<left\|right\|up\|down\|front>` | **ACTING — do not call** | `debug_api.py:447-448` | `dispatch_tool_call("look", …)` — moves the head. |
| GET | `/stop` | **ACTING — do not call** | `debug_api.py:449-450` | `dispatch_tool_call("stop_moves", …)` — clears the move queue. Sounds benign; it is still a command that changes what the robot is doing. |

The acting routes all funnel through `_dispatch` (`debug_api.py:287-295`),
which hands the call to `dispatch_tool_call` on the app's asyncio loop. The
read-only routes never touch it. That split is the whole safety story for this
port: **if a probe's handler does not reach `_dispatch`, and is not
`_clear_emotions`, it cannot make the robot act.**

### Safe probes for 8765

```
curl -s -m 5 -w '%{time_connect} %{time_total} %{http_code}\n' http://<addr>:8765/
curl -s -m 5 -w '...' http://<addr>:8765/movement/status
curl -s -m 5 -w '...' http://<addr>:8765/emotion/status
curl -s -m 5 -w '...' http://<addr>:8765/commanded_pose.json
curl -s -m 5 -w '...' 'http://<addr>:8765/audio/events?n=5'
curl -s -m 10 -o frame.jpg -w '...' http://<addr>:8765/camera/latest.jpg
```

`n=5` deliberately, not the default 200 — smallest body that proves the route.

There is no `/health` and no `/version` on this port. `/` is the closest thing
to a liveness check, and `/movement/status` is the closest thing to a state
endpoint.

## 3. Outbound WebSockets — the Pi is the client, nothing to probe

| URL (default) | Direction | Source |
|---|---|---|
| `ws://localhost:18792/robot` (`REACHYD_URL`) | Pi → brain (reachyd). Today `localhost` because the Mac tunnelled it; on the GX10 this becomes the brain's address. | `robot/src/rrrobot/config.py:102`, used at `robot/src/rrrobot/brain_bridge.py:355` |
| `ws://10.0.0.26:18800/v1/realtime` (`CORTEX_WS_URL`) | Pi → Cortex gateway, STT/TTS | `robot/src/rrrobot/config.py:28`, `robot/src/rrrobot/voice/cortex_client.py:12` |
| `ws://10.0.0.26:18801/v1/ambient` (`AMBIENT_WS_URL`) | Pi → Cortex earshot, ambient audio | `robot/src/rrrobot/config.py:655` |

The only server-side sockets `robot/` ever creates besides port 8765/7860 are a
**Unix** socket for the Coral sidecar (`robot/src/rrrobot/coral/sidecar.py:426-428`),
which is not reachable over the network.

Consequence for the brief's step 3: the WebSocket connect-and-close test has no
Pi-side target from this repo. If a 101 is wanted, it belongs against the SDK
daemon on 8000 (unknown, untestable from source) or against the *brain* side
later, not against the robot app.

## 4. Ports 8000 — the SDK daemon, routes referenced by this repo

Source is `reachy_mini.daemon.app.main` in the Pollen SDK, not vendored here
(`robot/tools/camera_override/daemon_main.py:1052` runs it via `runpy`). Only
the routes the RRRobot scripts call are known:

| Method | Path | Read-only? | Source |
|---|---|---|---|
| GET | `/api/apps/current-app-status` | **read-only** | `robot/robot_status_mac.sh:64`, `robot/stop_mac.sh:85,112`, `robot/stop.bat:53,81` |
| GET | `/api/volume/current` | **read-only** | `robot/robot_volume_mac.sh:54` |
| GET | `/api/camera/specs` | **read-only** | `robot/src/rrrobot/_camera_override.py:48` |
| POST | `/api/apps/start-app/<app>` | **ACTING — do not call** | `robot/start_mac.sh:68`, `robot/start.bat:36` |
| POST | `/api/apps/stop-current-app` | **ACTING — do not call** | `robot/stop_mac.sh:85`, `robot/stop.bat:53` |
| POST | `/api/volume/set` | **ACTING — do not call** | `robot/robot_volume_mac.sh:59` |

Safe probe: a TCP connect to `<addr>:8000`, and if it accepts,
`curl -s -m 5 GET /api/apps/current-app-status` and `/api/volume/current`.
Both are GETs that report state. If the daemon is loopback-bound the connect
simply refuses, which is the answer.

## 5. A file big enough for a transfer test

There is **no static-asset route and no large file** on either Pi port. The
candidates, in order:

1. **`/camera/latest.jpg` fetched repeatedly.** ~200 KB per frame at quality 65
   (`debug_api.py:265-268`; the pre-change quality 85 was ~480 KB). Fifty
   fetches ≈ 10 MB. Caveats, both from the source comments: when the daemon's
   hardware JPEG path is live the bytes are already encoded and the fetch is
   cheap (`debug_api.py:222-241`); when it falls back to `cv2.imencode` the
   Mac's presence daemon measured **0.4–1.1 s per fetch on the CM4 + Wi-Fi**
   (`debug_api.py:141-144`), which means the number measured would be the Pi's
   encoder, not the link. Send no `If-None-Match`, or every fetch after the
   first on an unchanged frame returns a bodiless 304.
2. **`/audio/events?n=<large>`** would return a big JSON body, but it makes the
   CM4 parse that many JSONL rows to build it. Cost falls on the robot, and the
   body size is unpredictable. Not preferred.
3. **`iperf3`** — *not installed on the GX10* (`which iperf3` empty, checked
   2026-09-06) and there is no evidence in this repo of it on the Pi.

So the honest fallback head-link number is option 1, reported with the caveat
that it includes per-frame encode time on the CM4 unless the hardware JPEG
branch is serving. Anything better needs a file placed on the Pi, which needs
an SSH login this task does not perform.

## 6. The forbidden list, in one place

Never, in this task or any read-only task:

- any `POST` to port 8000 (`start-app`, `stop-current-app`, `volume/set`)
- `GET /emotion/<name>`, `GET /emotion/<name>?hold=`, `GET /emotion/clear`
- `GET /look/<direction>`
- `GET /stop`
- any SSH login to `pollen@…`
- anything on the brain's `/v1/complete*`, `/v1/wake` or `chat.send` paths
  (`AGENTS.md:65`) — those live on the Mac, not the Pi, and are listed only so
  the boundary is explicit.

## 7. Addendum, 2026-09-06: what the network said that the source could not

Added after the probes ran. The source survey above was written first and is
unchanged; this section only records where the live robot corrected or extended
it.

1. **The daemon on :8000 is LAN-bound, not loopback-bound.** §1 recorded this
   as unknown because every script reaches it as `localhost` from inside SSH.
   It answers directly from the GX10: `GET /api/apps/current-app-status`,
   `/api/volume/current` and `/api/camera/specs` all returned 200
   (`logs/50-http-probes.txt`). The uncertainty is resolved.

2. **The daemon advertises a WebSocket the source never mentions.** Its
   `_reachy-mini._tcp` mDNS TXT record (`logs/10-avahi-browse.txt:254-258`)
   carries `api=rest+ws`, `ws_path=/ws/sdk`, `caps=camera,mic,speaker,motion,apps`,
   `model=Reachy Mini Wireless`, `version=1.10.0`, `unit_id=aa499ecc8712f9f2`.
   So the Pi's full WebSocket surface is `ws://10.0.0.43:8000/ws/sdk`, owned by
   Pollen's daemon, not by `robot/`. It was **not** connected to — reasoning in
   `logs/60-websocket.txt`. Treat it as **acting-capable until proven otherwise**:
   it is the SDK control plane and its connect-side behaviour is unreadable from
   this repo.

3. **The daemon also serves a root page**, `GET /` → 200, 4112 bytes,
   `text/html`, titled "Reachy Mini Dashboard - Deprecated"
   (`logs/51-daemon-root.txt`). Read-only. Its images are hosted on
   huggingface.co, so it is not a source of local bytes.

4. **Port 7860 is refused**, as §1 predicted. Port 22 is open. Port 8765 is
   **refused**, because the rrrobot app was not running —
   `GET /api/apps/current-app-status` returned `null`. None of the §2 routes
   could be exercised, safe ones included.

   **Re-checked 2026-09-06 03:16 UTC with the app started (see §8): still
   refused.** The app was launched, ran ~2 minutes and exited with code 1
   before the debug API binds, so 8765 never opened.

5. Revised port table as observed:

   | Port | State, first run 02:0x UTC | State, re-run 03:16 UTC (app started) | Note |
   |---|---|---|---|
   | 22 | open | open, connect 3.70/5.71/6.82 ms | sshd. Not logged into, either run. |
   | 8000 | open, answers on the LAN | open, connect 3.54/7.29/7.94 ms | Pollen daemon 1.10.0, REST + `/ws/sdk` |
   | 7860 | refused | refused | expected — Gradio mode not in use |
   | 8765 | refused | **still refused** (`ECONNREFUSED`, TCP RST) | app exits before `main.py:1019-1026` binds it |

---

## 8. Re-run 2026-09-06 03:12-03:21 UTC, rrrobot app started

Ryan started the app. The daemon confirmed it (`current-app-status` →
`state:"running"` at 03:12:56 UTC), then it **exited with code 1** and the
status went to `state:"error"`. **No route in §2 has ever been verified against
a live app.** §2 remains source-derived, and the read-only/acting split remains
the `_dispatch` / `_clear_emotions` test, unchanged.

Status of every route this inventory lists, as measured:

| Port | Route | Class | Verified live? |
|---|---|---|---|
| 8765 | `GET /` | read-only | **no** — refused, both runs |
| 8765 | `GET /emotion/status` | read-only | **no** — refused, both runs |
| 8765 | `GET /movement/status` | read-only | **no** — refused, both runs |
| 8765 | `GET /commanded_pose.json` | read-only | **no** — refused, both runs |
| 8765 | `GET /camera/latest.jpg` | read-only | **no** — refused, both runs |
| 8765 | `GET /audio/events?n=` | read-only | **no** — refused, both runs |
| 8765 | `/emotion/<name>`, `/emotion/clear`, `/look/<dir>`, `/stop` | **acting** | never called, by rule |
| 8000 | `GET /api/apps/current-app-status` | read-only | **yes** — 200, 967 B, `state:"error"` |
| 8000 | `GET /api/volume/current` | read-only | **yes** — 200, 61 B |
| 8000 | `GET /api/camera/specs` | read-only | **yes** — 200, 843 B |
| 8000 | `GET /` | read-only | **yes** — 200, 4112 B |
| 8000 | `POST /api/apps/start-app/<app>`, `stop-current-app`, `/api/volume/set` | **acting** | never called, by rule |
| 8000 | `ws://…/ws/sdk` | **treat as acting** | never connected to, by rule |
| 7860 | `GET /` | read-only | refused, both runs (Gradio not in use) |

Why 8765 stays shut, from the daemon's own `error` field:

```
RuntimeError: Audio subprocess error before ready: TimeoutError: timed out
during opening handshake        (rrrobot/audio_bridge.py:353, :390)
```

That handshake is `CORTEX_WS_URL = ws://10.0.0.26:18800/v1/realtime`
(`robot/src/rrrobot/config.py:28`). `10.0.0.26` drops ICMP 3/3 and times out on
TCP connect to `:18800` and `:18801` (`logs/54-cortex-reachability.txt`). The
debug API is started at `robot/src/rrrobot/main.py:1019-1026`, which is
downstream of `await self.audio.start()` at `:964`, so the process dies before
the bind. **Port 8765 has a hard startup dependency on the cortex host.**

Consequence for anyone using this inventory: the §2 routes are what the source
says the app exposes. Whether it answers them is still unknown, and will stay
unknown until cortex is reachable or `CORTEX_WS_URL` is overridden at launch.
