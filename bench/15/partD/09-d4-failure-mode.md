# task 15 Part D.4: what the robot does if the head link drops

Read-only. `~/Repos/RRRobot` at **`487a4db`** on branch `hexapod/tts-driven`
(`git log --oneline -1`); the only modification in that tree is the deploy
script's own patch bump of `robot/pyproject.toml`. Nothing was edited.
Brain side read from this repo at HEAD `f287ace`.

Recorded 2026-09-07T02:2xZ on `gx10-1`. The live unplug is **Ryan's step and is
not done** — he is absent tonight. Everything below is the code plus one
*natural experiment*: the D.1 brain restart at 01:55:49Z dropped both sockets
while they still pointed at Wi-Fi, and the Pi's journal timed the recovery.

## The three sockets, and there are three, not two

| socket | class | URL env | opened by | who reconnects | interval |
|---|---|---|---|---|---|
| `/robot`, 18792 | `BrainTransport` (`robot/src/rrrobot/brain_bridge.py:56`) | `REACHYD_URL` (`config.py:109`) | once, at app start | `_reconnect_with_backoff` (`brain_bridge.py:228-245`) | **1 s, doubling to a 30 s cap, forever** |
| `/v1/realtime`, 18800, **mic up (STT)** | `CortexSttClient` (`voice/cortex_client.py:150-157`) | `CORTEX_WS_URL` (`config.py:28`) | once, at app start | `_reconnect_scribe` (`audio_subprocess.py:4446-4477`), driven by `_scribe_consumer` | **immediate first attempt, then a flat 2 s, forever** |
| `/v1/realtime`, 18800, **audio down (TTS)** | `CortexTtsClient._ensure_open` (`voice/cortex_client.py:515-538`) | the same `CORTEX_WS_URL` | **per reply** | nobody — one attempt | **no retry inside a reply**; the next reply opens a fresh socket |

`ss` shows two established connections because the TTS socket is short-lived:
one per reply, opened when the gateway drives audio and closed at `audio.end`.
That is why `bench/15/partD/04-d2-deploy.txt`'s `ss` sometimes shows two peers
on 18800 and sometimes one.

## Socket by socket, what a drop does

### 1. `/robot` — `BrainTransport`

`_reader` (`brain_bridge.py:209-226`) ends on any exception from the websocket
iterator, logs `BrainTransport reader ended: <reason>`, sets `_connected = False`,
**fails every in-flight ack with `ConnectionError("brain disconnected")`** so a
`chat.send` does not hang its full 30 s timeout (H4), clears the per-run
accumulators, and — unless `disconnect()` set `_shutdown` — starts
`_reconnect_with_backoff`.

The backoff (`brain_bridge.py:228-245`) is: **sleep `delay`, try `_open()`,
on failure log and `delay = min(delay*2, 30)`**, starting at `_RECONNECT_BASE_S
= 1.0` and capping at `_RECONNECT_MAX_S = 30.0`. It **never gives up** and it
**never changes the URL**. So the sleep sequence is 1, 2, 4, 8, 16, 30, 30, 30 …
— worst case a 30 s hole between attempts once a drop has lasted about a minute.

While it is down: `send_request` returns `{"ok": False, "error":
{"code": "NOT_CONNECTED"}}` immediately (`brain_bridge.py:161-163`), so the
robot's own turns fail fast rather than block.

### 2. `/v1/realtime` STT — `CortexSttClient`

`_scribe_consumer` (`audio_subprocess.py:3578-3602`) sees either an exception
from `receive_transcript` or a `None` (the read loop saw `ConnectionClosed`),
logs `scribe … reconnecting`, and calls `_reconnect_scribe`, which closes the
client and then loops `start()` — **the first attempt is immediate**, and only
a *failure* costs a **flat 2 s** wait (`audio_subprocess.py:4466-4477`) —
forever, until `_stop` is set. Measured at the D.1 restart: `scribe stream
closed — reconnecting` at 01:55:49.930, the immediate attempt failing at
01:55:49.938 with `[Errno 111] Connect call failed ('10.0.0.44', 18800) —
retrying in 2s`, and `Scribe WS reconnected` at 01:55:51.956, i.e. **+2.03 s**.

While it is down, `_mic_consumer`'s `send_pcm` raises
`RuntimeError("CortexSttClient not started")` on **every** 20 ms chunk, and the
caller catches and logs it. That is the
`cortex stt send failed: CortexSttClient not started` line that fills the
journal in `bench/15/partD/05-d2-pi-journal-masked.txt` — **measured at
32.2 lines/s** over the 1.9 s of the D.1 restart outage (62 lines, two 3 ms
apart every ~61 ms; `bench/15/partD/10-d4-outage-log-rate.txt`). Those chunks are lost: speech during an outage is not
buffered and is never transcribed. The consumer itself is additionally wrapped
in `_supervise` (`audio_subprocess.py:1644`, `3548-3576`), which restarts it
after an unhandled crash on a 0.5 s → 10 s backoff.

### 3. `/v1/realtime` TTS — `CortexTtsClient`

`_ensure_open` (`voice/cortex_client.py:515-538`) makes **one** attempt. On
failure it logs `cortex tts connect failed: …`, sets `_closed = True` and pushes
the end sentinel into the audio queue, so `audio_chunks()` returns immediately
and **that reply is silent**. There is no retry and no backoff. The next reply
constructs a new client and tries again. So a link drop costs the reply that
was in flight and any reply attempted during the outage, and costs nothing
after it.

## Will it fall back to Wi-Fi? No.

`REACHYD_URL` and `CORTEX_WS_URL` are read once, as **literal strings**, into
`config.py:109` and `config.py:28`, and every reconnect path above re-dials
`self._url` — the same string. There is **no candidate list, no DNS name, no
second address, no health-based failover** anywhere in the robot's code. With

    REACHYD_URL=ws://192.168.88.1:18792/robot
    CORTEX_WS_URL=ws://192.168.88.1:18800/v1/realtime

**a link drop makes the robot deaf and mute until the link comes back**, no
matter that `10.0.0.44` is still up on Wi-Fi and the brain is still listening
there (`BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1` — the Wi-Fi listener is
deliberately kept so that a *redeploy* can put the robot back on Wi-Fi in one
`make robot-deploy`, but the running app will never choose it by itself).

The recovery for a link that will not come back is therefore an operator action,
not an automatic one: set the two overrides back to `10.0.0.44` in
`body/env/overrides.env` and `make robot-deploy ROBOT_FLAGS=--yes` over Wi-Fi
ssh. That path is proven — it is exactly what step 0 did on 2026-09-06.

## What NetworkManager does to the addresses, and the EADDRNOTAVAIL race

Both ends now hold `ipv4.method manual` (`bench/15/partD/00-gx10-link-address.txt`),
so on a cable pull NetworkManager takes the device down and **removes the
address**; on replug it re-adds it. Part B measured what that costs: for **1 to
2 s after the address is re-added**, a connect bound to it fails with
`EADDRNOTAVAIL` (18 of 20 connects failed 1 s after activation; 20 of 20
succeeded 8 s after). Both persistent reconnect loops tolerate that by
construction — `EADDRNOTAVAIL` is just another exception, logged and retried —
so the only cost is one wasted attempt, and the flat-2 s scribe loop pays it
sooner than the doubling `/robot` loop.

## How long until the drop is even noticed

`websockets` **15.0.1** on the Pi, with the library defaults
`ping_interval=20 s`, `ping_timeout=20 s`, `open_timeout=10 s`, `close_timeout=10 s`
(read from the installed package over ssh). So:

* if the app is **sending** when the link goes (mic PCM up every 20 ms, or TTS
  audio down), the kernel reports the failure within a second or two and the
  reconnect starts at once;
* if the socket is **idle**, the drop is invisible until a ping goes unanswered:
  worst case **~40 s** (one interval plus one timeout).

In practice the mic socket is never idle for long (there is an explicit
keepalive at `voice/cortex_client.py:172-200`), so the STT socket notices fast.
`/robot` can be genuinely idle between turns and is the one that may take up to
40 s.

## The brain's side: it does nothing, by design

The brain is the **server**; it never dials the robot.

* `/robot` (`brain/src/brain/body/server.py:160-201`): on `WebSocketDisconnect`
  the `finally` runs `hub.unregister(client)` — which drops the client from the
  session and pushes the `CLOSE` sentinel so the pump task ends
  (`brain/src/brain/body/hub.py:115-122`) — cancels the pump, and logs
  `robot <id> disconnected from session reachy`. `Hub.broadcast`
  (`hub.py:133-140`) then iterates an **empty** client tuple, so frames for that
  session are dropped silently. A run in flight is not aborted by the
  disconnect; it finishes and its frames go nowhere.
* `/v1/realtime` (`brain/src/brain/gateway_voice/server.py:203-208`): the
  `finally` runs `session.aclose()` and logs
  `voice: socket closed on session reachy`.
* The brain keeps listening on all three addresses. When the robot's own loops
  come back, it accepts with a **new** client id — which is why the log shows
  `robot-25e8ac25` then `robot-528d4697` in
  `bench/15/partD/04-d2-deploy.txt`.

## The natural experiment: the D.1 restart, measured

The brain restart at **01:55:49.9Z** closed both sockets with `1012 (service
restart)` while the robot still pointed at `10.0.0.44`. From the masked journal
(`bench/15/partD/05-d2-pi-journal-masked.txt`, Pi clock UTC+1):

| t (UTC) | line | Δ from the drop |
|---|---|---|
| 01:55:49.929 | `cortex STT WS closed: received 1012 (service restart)` | 0 |
| 01:55:49.942 | `BrainTransport reader ended: received 1012 (service restart)` | 0 |
| 01:55:50.969 | `BrainTransport reconnect failed ([Errno 111] Connect call failed ('10.0.0.44', 18792)); retrying in 1s` | **+1.03 s** (the first backoff sleep) |
| 01:55:49.930 | `scribe stream closed — reconnecting` | +0.00 s |
| 01:55:49.938 | `scribe reconnect failed: [Errno 111] Connect call failed ('10.0.0.44', 18800) — retrying in 2s` | **+0.01 s** (the immediate attempt) |
| 01:55:51.956 | `cortex STT WS connected (ws://10.0.0.44:18800/…)` + `Scribe WS reconnected` | **+2.03 s** (attempt 2, after the flat 2 s) |
| 01:55:53.002 | `BrainTransport reconnected to ws://10.0.0.44:18792/robot` | **+3.06 s** (attempt 2, after the doubled 2 s sleep) |

That is the documented backoff behaving exactly as written: 1 s then 2 s on
`/robot`, immediate-then-2 s on the scribe, and both back inside 3.1 s of a brain that
took 1.3 s to start listening. It is the closest thing this session has to the
unplug, and it exercised the same code paths — but it is **not** the unplug: a
service restart leaves the address, the route and the ARP entry in place and
gives an immediate `ECONNREFUSED`, whereas a cable pull removes the address and
gives `ENETUNREACH`/`EADDRNOTAVAIL` and, on an idle socket, up to 40 s of
silence first.

## What Ryan's unplug/replug should show — **needs Ryan**

With the app on the link and the brain bound to all three addresses:

1. **Unplug `enP7s7`.** `ip -br addr` on the GX10 loses `192.168.88.1` (NM
   deactivates the manual profile on carrier loss); the Pi's `eth1` loses
   `192.168.88.2` the same way. `ip neigh` empties on both.
2. **Within ~1 s if the robot was talking or listening, and up to ~40 s if it
   was idle**, the Pi's journal shows `BrainTransport reader ended: …` and
   `scribe stream closed — reconnecting` / `scribe receive raised: …`.
3. **The brain's log** shows `robot <id> disconnected from session reachy` and
   `voice: socket closed on session reachy`, once each, and `ss -tn` on the
   brain loses both `192.168.88.2` peers.
4. **During the outage**: the journal fills with
   `cortex stt send failed: CortexSttClient not started` at ~32 lines a second; `BrainTransport reconnect failed (…); retrying in Ns` with N going
   **1, 2, 4, 8, 16, 30, 30, …**; and `scribe reconnect failed: … — retrying in
   2s` every 2 s. **Any speech in this window is lost and any reply is silent.**
5. **Replug.** The addresses come back; expect **one** failed attempt with
   `EADDRNOTAVAIL` or `Network is unreachable` from whichever loop fires inside
   the first second or two (Part B's race), then:
   * the scribe reconnects within **≤ 2 s** of the address returning (it retries
     every 2 s regardless of outage length — there is no growing backoff there)
     (`Scribe WS reconnected` / `cortex STT WS connected (ws://192.168.88.1:18800/…)`),
   * `/robot` reconnects on its **next** scheduled attempt — which is the number
     to write down, because it depends on how long the outage lasted: a 5 s
     outage costs ≤ 4 s more, a 5-minute outage costs **up to 30 s** more
     (`BrainTransport reconnected to ws://192.168.88.1:18792/robot`).
6. **The brain's log** then shows a **new** `robot robot-<newid> connected to
   session reachy` and a fresh `WebSocket /robot [accepted]` with peer
   `192.168.88.2`, and `ss -tn` shows both peers again.
7. **Never expect a Wi-Fi frame.** If anything in the journal reconnects to
   `10.0.0.44` after the unplug, the URLs were not what this record says they
   were.

The number worth recording from that test is **`/robot`'s replug-to-reconnected
gap against the length of the outage**, because that is the only place the
30 s cap can bite, and it is the one thing this session could not measure
without him.
