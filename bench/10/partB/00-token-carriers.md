# Task 10 Part B — token carriers, deploy path, verification checklist

Research only, written 2026-09-06 on gx10-1. Nothing outside this file was
touched. Every line number below was read at that date; no token value is
printed anywhere in this file (only lengths, from `awk`).

---

## 1. What the contract says about `/robot` auth

`docs/contracts/body-protocol-v1.md:32-36` (section 1 table):

| row | contract text | cited source |
| --- | --- | --- |
| Auth | "if the brain is configured with a token, the client must present it as `?token=<t>` or header `Authorization: Bearer <t>`; with no token configured every connection is accepted" | `app.py:197-201` (RRRobot reachyd) |
| Unauthorized | "the server accepts the socket, then closes it with code `4401` and returns; no frame is sent" | `app.py:342-345`, `tests/golden/test_ws.py:139-145` |
| How the Pi finds the brain | env `REACHYD_URL` (default `ws://localhost:18792/robot`), env `REACHYD_TOKEN` (default unset) | `robot/src/rrrobot/config.py:100-103`, `main.py:255-262` |
| **Pi auth method** | **"header only (`Authorization: Bearer`), never the query string; needs `websockets>=14` for `additional_headers`"** | `brain_bridge.py:108-114`, `robot/pyproject.toml:42` |

So: two carriers are *accepted* on `/robot`; the Pi *sends* exactly one, the
header. The refusal is **post-accept close 4401**, not an HTTP status. Also
`docs/contracts/body-protocol-v1.md:614` names the same lines in the
traceability table (`app.py:197-201,340-382` / `brain_bridge.py:57-121`).

## 2. What the brain checks today

`brain/src/brain/body/server.py`:

- `:54` `UNAUTHORIZED_CLOSE_CODE = 4401`
- `:161-164` — **`await websocket.accept()` comes FIRST**, then
  `if not _authorized(...): await websocket.close(code=UNAUTHORIZED_CLOSE_CODE); return`
  with the comment "Contract 1: accept, then close 4401; no frame is sent."
- `:205-212` `_authorized()`: **query first, header second**, and a plain `==`:

      if not token: return True                                   # empty = open
      if websocket.query_params.get("token") == token: return True
      header = websocket.headers.get("authorization") or ""
      return header.removeprefix("Bearer ").strip() == token

  Two differences from the voice path: order is reversed, and the comparison
  is `==`, **not `hmac.compare_digest`**. `removeprefix` also means a bare
  token with no `Bearer ` prefix is accepted (removeprefix is a no-op then).
- Config: `brain/src/brain/app.py:137` `token=get("BRAIN_TOKEN") or None`, i.e.
  **empty string means accept all**. The unit reads
  `EnvironmentFile=-/home/ryan/.config/hexapod/brain.env`
  (`deploy/brain.service:209`), documented at `deploy/brain.env.example:42-52`
  ("EMPTY MEANS OPEN ... that is the deployed state today because the robot's
  own `REACHYD_TOKEN` is empty, and closing it means setting both sides at
  once").
- Contract test that pins the behaviour:
  `tests/contract/test_body_protocol_v1.py:250-268` —
  `test_an_unauthorized_socket_is_closed_with_4401_and_no_frame` and
  `test_the_pi_may_authorize_with_a_bearer_header`. Any change to the refusal
  shape breaks these two.

**Current live state (values not printed, lengths only):**

    ~/.config/hexapod/brain.env   BRAIN_TOKEN len=0      BRAIN_VOICE_TOKEN len=43   (0600)
    body/env/robot.env:16         REACHYD_TOKEN len=0
    body/env/robot.env:222        CORTEX_AUTH_TOKEN len=43

So `/robot` is open on both ends today, and the voice path is already closed.
Note `brain/src/brain/gateway_voice/config.py:103`:
`token = BRAIN_VOICE_TOKEN or BRAIN_TOKEN or None` — **setting `BRAIN_TOKEN`
does not disturb the voice token** while `BRAIN_VOICE_TOKEN` stays set. If
`BRAIN_VOICE_TOKEN` were ever cleared, the new `BRAIN_TOKEN` would silently
become the voice token too and the Pi's `CORTEX_AUTH_TOKEN` would stop
matching. Leave `BRAIN_VOICE_TOKEN` as it is.

## 3. The voice pattern to mirror

`brain/src/brain/gateway_voice/server.py:96-98` — the check runs **before**
`accept()`:

    if not _authorized(websocket, config.token):
        await websocket.close(code=protocol.UNAUTHORIZED_CLOSE_CODE)
        return
    await websocket.accept()

`:164-177` `_authorized()`: **`Authorization: Bearer` first, then `?token=`**,
both compared with `hmac.compare_digest` (`_equal`). Docstring `:9-21` records
why: the Pi sends both carriers always (`cortex_client.py:67-74`), the query
form is the one uvicorn writes to the log, so `install_token_masking` handles
the log; and "a client most likely sees an HTTP 403 handshake failure instead
of that code". Measured, not assumed: `bench/09/partC/smoke.txt:357,365-367`
("wrong token refused: InvalidStatus server rejected WebSocket connection:
HTTP 403") and `bench/09/partD/03-verify.txt:99-100,119-122`
(`"WebSocket /v1/realtime" 403`, `connection rejected (403 Forbidden)`).

**A pre-accept close is delivered as HTTP 403; a post-accept close is delivered
as 101 + close frame 4401.** `/robot` is the second shape, `/v1/realtime` the
first. This is the single most important asymmetry for Part B's verification.

## 4. The Pi's `/robot` client — exactly how it sends `REACHYD_TOKEN`

File: `/home/ryan/Repos/RRRobot/robot/src/rrrobot/brain_bridge.py`
(class `BrainTransport`, `bench/09/partD/SUMMARY.md`'s client).

| question | answer | file:line |
| --- | --- | --- |
| env key | `REACHYD_TOKEN`, `Optional[str]`, `os.getenv("REACHYD_TOKEN")`, default `None` | `config.py:103` |
| URL | `REACHYD_URL`, default `ws://localhost:18792/robot` | `config.py:102` |
| wired at startup | `BrainBridge(brain_url=config.REACHYD_URL, brain_token=config.REACHYD_TOKEN)` | `main.py:255-262` |
| resolution | `token = brain_token if brain_token is not None else getattr(config, "REACHYD_TOKEN", None)` | `brain_bridge.py:356` |
| **carrier** | `headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}` then `await connect(self._url, additional_headers=headers)` | `brain_bridge.py:107-114` |
| **query param?** | **No.** The comment at `:108` is explicit: "token via Authorization header, NOT the URL query string (no secret in proxy/WS logs, L15)". Nothing appends `?token=` on this path. The Pi never sets `?session=` either (`:62-66,104-105`). | `brain_bridge.py:108` |
| empty token | falsy `self._token` → `headers = {}` → a bare connect, which today's open brain accepts | `brain_bridge.py:109` |

**Only one carrier. Header, `Bearer `-prefixed, single space.** The brain's
`_authorized` reads the header case-insensitively via Starlette's headers and
strips `Bearer `, so the two match.

### 4b. How the Pi handles a refusal (4401 / 403 / any close)

- `_open()` (`:107-116`) has **no try/except**: a rejected handshake (403 →
  `websockets.InvalidStatus`) propagates out of `_open`.
- `BrainTransport.connect()` (`:120-124`) also does not catch, nor does
  `BrainBridge.connect()` (`:388-389`), nor `main.py:865`
  (`connected = await self.brain_bridge.connect()` — the `else` branch there
  only handles a `False` return, never an exception). `run()` wraps
  `_run_inner()` in `try/finally: await self._cleanup()` (`main.py:809-812`),
  so **a 403 at startup tears the app down and the daemon restarts it** —
  a crash loop, not a backoff.
- After a *successful* open, `_reader()` (`:209-231`) runs; when the socket
  ends (`finally`, `:225-231`) it clears state, fails pending acks, and
  spawns `_reconnect_with_backoff()` unless `_shutdown`.
- `_reconnect_with_backoff()` (`:233-250`): `_RECONNECT_BASE_S = 1.0`,
  `_RECONNECT_MAX_S = 30.0` (`:52-53`), `delay = min(delay*2, 30)` on each
  failed `_open`, **forever**, with no cap on attempts and **no special case
  for an auth failure**. A 403 here backs off properly (1→2→4…30 s).
- **The 4401 trap.** A post-accept 4401 makes `_open()` *succeed* (the
  handshake returns 101), so `_reconnect_with_backoff` returns and the delay
  resets; the reader then ends immediately on the close, and `finally` starts
  a *fresh* backoff task at `delay = 1.0`. Result: with a wrong/absent token
  against a token-configured brain, the Pi reconnects **once a second,
  forever**, never backing off, and each attempt is a full WS handshake in the
  brain's log. Worth recording in the results file; it is an argument for the
  voice path's pre-accept shape, but the contract and
  `tests/contract/test_body_protocol_v1.py:250-256` pin 4401, so this task
  should keep 4401 and note the cost rather than change the contract shape.

### 4c. The cortex client, for comparison (`CORTEX_AUTH_TOKEN`)

`/home/ryan/Repos/RRRobot/robot/src/rrrobot/voice/cortex_client.py:67-74`:

    def _realtime_url(base_ws_url: str, token: str) -> tuple[str, dict]:
        """... also appended as ?token= for parity with cortex's browser fallback."""
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        url = base_ws_url
        if token:
            url = f"{base_ws_url}?{urlencode({'token': token})}"
        return url, headers

**Both carriers, always** — header *and* query string. Used by
`CortexSttClient` (`:118-119`), the streaming TTS session (`:295-297`) and
`CortexWebSocketTTSClient` (`:580-592`). Env: `CORTEX_AUTH_TOKEN`
(`config.py:29`), wired at `audio_subprocess.py:1518,1539`; the ambient
sidecar reuses the same value (`audio_ambient.py:490`, "earshot shares the
gateway AUTH_TOKEN ... reuse the cortex token rather than adding a second
secret to the .env").

That query carrier is exactly what put clear text in `brain.log`
(`bench/09/partD/03-verify.txt` FINDING 1) and why `install_token_masking`
exists. **`/robot` cannot leak the same way**: the Pi sends the header only,
and uvicorn logs the request line, not headers. The masking filter
(`brain/src/brain/app.py:535-598`) covers `token=<v>` and `Bearer <v>` in a
record's msg or args over `MASKED_LOGGERS = ("uvicorn.access", "uvicorn.error",
"uvicorn", "websockets")` plus root — so a `REACHYD_TOKEN` value would only be
masked if it appears behind one of those two prefixes, which is the only way
it can appear.

## 5. The merged-`.env` write path in `body/deploy`

Flow in `body/deploy/robot_deploy.py` (`:266-317`):

1. `base_text = ROBOT_ENV.read_text()` — `body/env/robot.env`, the last pull;
   the deploy **dies** if it does not exist (`:234-238`).
2. `overrides = parse_env(OVERRIDES.read_text())` — `body/env/overrides.env`,
   tracked, "and it never holds a secret" (its own first line).
3. `merged_text, notes = merge_overrides(base_text, overrides)`
   (`_common.py:150-186`): an active `KEY=` line is **rewritten in place**
   (position and trailing comment preserved); a key absent or only present
   commented-out is **appended** in one marked block at the end; keys not named
   in the overrides are untouched.
4. Masked diff printed via `diff_env(...)` (`:275-279`).
5. Confirm, then `MERGED_ENV.write_text(...)`, `chmod 0600`, history copy
   `body/env/history/<UTC>-deploy.env` (0600), `scp` to the robot,
   `ssh chmod 600` on the remote, then `systemctl restart reachy-mini-daemon`
   (`:301-317`).

Masking (`_common.py:8-11,57,73-86`): `SECRET_RE = re.compile(r"KEY|TOKEN|SECRET|PASSWORD")`,
`is_secret(key)` matches on the upper-cased key, and `mask()` renders
`<masked:N chars>` / `<masked:empty>` — a length, deliberately not a hash.
Comparison happens on real bytes, only rendering is masked. **`REACHYD_TOKEN`
contains `TOKEN`, so it is already masked everywhere this tooling prints**, in
`robot_env.py`'s pull diff and `robot_deploy.py`'s pre-write diff alike.

### 5b. Proposed `@secret:` reference syntax (Part B.1)

`merge_overrides` today copies override values verbatim; there is no
indirection. The minimal change, in `body/env/overrides.env`:

    # Value lives in ~/.config/hexapod/robot-secrets.env (0600, never in git).
    REACHYD_TOKEN=@secret:REACHYD_TOKEN

and in `_common.py`, a resolver applied to the overrides dict *before*
`merge_overrides` is called (so `merge_overrides` itself stays value-in,
value-out and its behaviour is unchanged):

    SECRETS_FILE = Path.home() / ".config" / "hexapod" / "robot-secrets.env"
    SECRET_REF = re.compile(r"^@secret:(?P<name>[A-Za-z_][A-Za-z0-9_]*)$")

    def resolve_secret_refs(overrides: dict[str, str],
                            path: Path = SECRETS_FILE) -> dict[str, str]:
        """`@secret:NAME` -> the value of NAME in ~/.config/hexapod/robot-secrets.env.
        Never printed: every key that can carry one matches SECRET_RE, so mask()
        already covers it. A missing file or missing NAME is a hard die()."""

Rules to write down with it:
- Only `@secret:NAME` (anchored, whole value) is a reference; a value that
  merely starts with `@` is data.
- `die()` — never a silent empty — if the file is missing, is not 0600, or
  does not define `NAME`. An empty `REACHYD_TOKEN` reaching the robot is the
  exact failure this task is closing.
- The resolved value must **never** be printed: `--dry-run` writes
  `body/env/merged.env` (0600, gitignored) with the real value in it, which is
  correct and already 0600, but the *diff* is masked because the key matches
  `TOKEN`. Assert that in a test rather than trusting the regex.
- Add a check that `overrides.env` holds no *literal* secret-looking value:
  for every key matching `SECRET_RE`, require the value to be empty or an
  `@secret:` reference. That makes the file's "it never holds a secret" claim
  enforced instead of documented.
- Recommended: `robot-secrets.env` should carry only `REACHYD_TOKEN` for now
  (`CORTEX_AUTH_TOKEN` is already on the robot and is carried through
  untouched — do not add it to overrides).

## 6. Verification checklist for Part B

### (a) The brain rejects a bare connect

The contract wants **post-accept close 4401** on `/robot`
(`body-protocol-v1.md:33`, pinned by
`tests/contract/test_body_protocol_v1.py:250-256`). The voice path's HTTP 403
comes from checking *before* `accept()` — a different shape, and the one the
`websockets` client reports as `InvalidStatus`. Expect for `/robot`, with
`BRAIN_TOKEN` set:

- from `websockets`: the connect **succeeds**, then raises
  `ConnectionClosedError` with `rcvd.code == 4401`, no frame received;
- in `brain.log`: an ordinary `"WebSocket /robot" 101` line (**not** a 403),
  plus `robot ... connected`? — no: `hub.register` happens after the auth
  check (`server.py:161-167`), so no connect log line is emitted for a
  refused socket. A refused connect is therefore near-silent in the log;
  count it at the client instead.

Record which shape is observed. If Part B decides `/robot` should refuse
pre-accept like the voice path (the 4c reconnect-loop argument), that is a
contract change plus two test edits, and belongs in the results file as a
decision, not a silent edit.

### (b) The robot reconnects with the token

1. Set `BRAIN_TOKEN` in `~/.config/hexapod/brain.env` (0600 already), restart
   the brain (`systemctl --user restart brain` per `deploy/brain.service`), so
   the masking filter is re-installed at start (`app.py:488,636`).
2. `make robot-pull-env` (never deploy from an unpulled file), add the
   `@secret:` line to `body/env/overrides.env`, `make robot-deploy`.
3. Confirm the merged file on the robot has a non-empty `REACHYD_TOKEN`
   **without printing it**, e.g. over ssh:
   `awk -F= '/^REACHYD_TOKEN=/{print "len="length($2)}' <remote .env>`.
4. On the Pi's journal, look for `BrainTransport connected to ws://10.0.0.42:18792/robot`
   (`brain_bridge.py:122`) and, after the brain restart,
   `BrainTransport reconnected to ...` (`:246`). Both sockets: the voice one is
   the cortex client, unchanged by this task.
5. Negative control worth doing once: with the brain token set and the robot's
   still empty, confirm the 1 s reconnect loop from 4c — it is the symptom an
   operator will actually see if the two halves drift.

### (c) Third-host bare connect refused

The robot itself is the third host (a different machine from gx10-1, already
reachable over ssh with `$RRROBOT_SSH_KEY`). Do it with **stdlib only** so it
does not depend on the app venv's `websockets`, and so it can read the raw
close frame that `/robot` sends after the 101:

    ssh -i "$RRROBOT_SSH_KEY" reachy@<robot-host> python3 - <<'PY'
    import socket, base64, os
    s = socket.create_connection(('10.0.0.42', 18792), 5); s.settimeout(5)
    s.sendall(b'GET /robot HTTP/1.1\r\nHost: 10.0.0.42:18792\r\n'
              b'Upgrade: websocket\r\nConnection: Upgrade\r\n'
              b'Sec-WebSocket-Key: ' + base64.b64encode(os.urandom(16)) + b'\r\n'
              b'Sec-WebSocket-Version: 13\r\n\r\n')
    d = s.recv(4096)
    head, _, rest = d.partition(b'\r\n\r\n')
    print('status:', head.split(b'\r\n')[0].decode())
    if not rest:
        rest = s.recv(64)
    if rest[:1] == b'\x88':                      # server close frame, unmasked
        print('close code:', int.from_bytes(rest[2:4], 'big'))
    else:
        print('no close frame; first bytes:', rest[:8].hex() or '(none)')
    PY

Expected with `BRAIN_TOKEN` set and no credential presented:
`status: HTTP/1.1 101 Switching Protocols` then `close code: 4401`
(4401 == 0x1131). If Part B moves `/robot` to a pre-accept refusal, the same
probe prints `status: HTTP/1.1 403 Forbidden` and no close frame — the probe
distinguishes the two shapes, which is why it is worth a stdlib script rather
than `websockets.connect`.

Positive control on the same host, one flag apart — add
`b'Authorization: Bearer ' + token + b'\r\n'` to the request and expect 101
with no close frame; read the token from the robot's own `.env` inside the
heredoc (`REACHYD_TOKEN=$(...)` would put it in the ssh command line and in
gx10-1's shell history — do not).

The gx10-side precedent for the whole probe is `bench/09/partD/probe42.py`
(same idea, `websockets`, token read from the environment and never printed).

## 7. Loose ends this research turned up

1. `body/server.py:205-212` uses `==`, not `hmac.compare_digest`, while the
   voice path uses it (`gateway_voice/server.py:174-177`). One-line fix while
   Part B is in this file.
2. Carrier order is reversed between the two paths (query-first on `/robot`,
   header-first on voice). The Pi only sends the header on `/robot`, so this
   is cosmetic — but making them agree removes a reader's double-take.
3. `removeprefix("Bearer ")` accepts a bare token with no scheme. Harmless,
   but not what the contract says.
4. `body/env/overrides.env`'s header says "Every other key on the robot --
   including every token -- is carried through untouched." Adding
   `REACHYD_TOKEN` makes that sentence wrong; update it in the same commit.
5. The log scrub command task 09 recorded, for Part B.3:
   `sed -E 's/(\?|&)token=[A-Za-z0-9_.:@+~-]+/\1token=<masked>/g'`
   (`bench/09/partD/06-rollforward.txt:8`, `05-rollback.txt:16`,
   `SUMMARY.md:47`). It only catches the **query** carrier — which is right,
   because that is the only shape a token can take in these logs.
