# Task 22 results: keys on the speech box

Brief: `docs/tasks/22-speech-box-keys.md`
Host: **`gx10-2`**. Parts A to C restarted nothing and touched none of the three
units, which served `gx10-1`'s brain throughout — this box has been the robot's
speech path since task 19 ended at 14:14Z. No GPU was used. Part D waits for a
window from the planning session.

Raw: `bench/22/`.

## Part A: what each engine can do on its own

Full record: `bench/22/part-a-mechanisms.md`. Scoped from installed source,
shipped docs and the binary's own strings — nothing was launched.

| Engine | Mechanism | Guarded | Open | Refusal |
|---|---|---|---|---|
| Tier B | `--api-key` **or `VLLM_API_KEY`** | `/v1`, `/v2`, `/inference`, `/cohere` | `/health`, `/metrics`, `OPTIONS` | `401` `{"error": "Unauthorized"}` |
| STT | `--api-key` only, no env var | `/v1/*` incl. `/v1/realtime` | `/health`, readiness, version, playground | `401` `missing or invalid bearer token` |
| TTS | our wrapper's `_require_bearer`, `TTS_API_KEY` | everything else | `/health`, `OPTIONS` | `401` `{"error": "Unauthorized"}` |

**`/health` is open on all three without configuration**, so task 19's readiness
barriers and the units' own `ExecStartPre` gates keep working. That was the
requirement and no engine needed persuading.

**The TTS check is in our own wrapper, not a proxy.** `run_server.py` imports the
upstream `openai_server`, decorates its `app`, and calls `main()` — so it holds
the FastAPI app before uvicorn serves it, and a middleware fits there. The
brief's fallback was a proxy; it is not being taken, because a proxy would add a
hop to a path task 19 measured at 20 ms on the robot's live speech.

The middleware is **inert while `TTS_API_KEY` is unset**, which is what made it
safe to land while the engine is serving the robot. Nothing changes until Part
D's restart.

### The STT WebSocket, and why the client sends the key twice

`docs/api.md` says "send `Authorization: Bearer <key>` to `/v1` routes (WebSocket
clients may use `?api_key=<key>`)". The engine's own browser playground, in the
binary's strings, uses the **header on HTTP and the query parameter on the
socket** — a browser cannot set a header on a WebSocket, so the query parameter
is the form the server certainly accepts on the upgrade. Whether the header is
also honoured there is stated nowhere and cannot be tested without restarting
STT with a key, which Part A does not do.

So the brain sends both. Guessing one and being wrong fails a cutover on the
robot's live speech path; sending both cannot, and it is the same secret over
the same connection either way. **Part D will show which one the server actually
checked** — that is the observation to make while the window is open.

## Part B: the brain's clients

`BRAIN_VOICE_STT_KEY` and `BRAIN_VOICE_TTS_KEY`, read in
`gateway_voice/config.py`, carried by `stt.py` and `tts.py`. Empty means send
nothing, so the local arm and this box before the cutover are unchanged. Twelve
tests in `tests/rules/test_voice_keys.py`, including a stub that refuses without
the header and accepts with it, and one asserting an empty key sends no header
at all.

### Tier B has no environment path, and that blocks Part D step 1

The brief asked which environment name the app reads the gateway key from. **There
isn't one.**

- `TierConfig.api_key` exists and `gateway.py:981` does send
  `Authorization: Bearer` when it is set.
- `GatewayConfig.from_mapping` can populate it from `gateway.tier_b.api_key`.
- **Nothing calls `from_mapping`** except one contract test.
- `app.py:742` builds `TierConfig(base_url=..., served_model_name=...)` and no
  key, and `app.Config` — "every knob this process reads at startup" — has no
  key field at all.

So Tier B's key can be set on the engine but the brain has no way to send it.
Part D step 1 restarts Tier B with a key and then expects the brain's Tier B
calls to succeed; they would fail closed until this exists.

**Done, at the planning session's request after this was reported:**
`Config.tier_b_key` reads `BRAIN_TIER_B_KEY` and is passed to
`TierConfig(api_key=...)`. Empty means the gateway sends no `Authorization`
header at all (`gateway.py:_headers`), so a local, unkeyed Tier B is unchanged.

No `BRAIN_TIER_A_KEY` was added. Tier A runs on `gx10-1` itself, on loopback,
and has nothing to authenticate to; an unused field would be a knob that has
never been exercised. When it needs one it is the same two lines.

**And it changed Part D's order.** The finding underneath it — that every engine
ignores a key until it is configured to check one — means the brain can take its
keys *first*, harmlessly, against engines that are still unkeyed. The planning
session re-ordered the cutover accordingly: `gx10-1`'s brain restarts first with
all three keys in `brain.env`, then each engine restarts with its own, verified
before the next. The brief's original order would have spent a fail-closed
minute on every engine.

## Part C: the keys and the overlays

Three independent `openssl rand -hex 32` keys in
`~/.config/hexapod/speech-box.env`, mode 600 — independent so that compromising
one engine does not hand over the other two.

**It cannot be committed**, twice over: the path is outside the repository (`git
check-ignore` refuses it as "outside repository", which is the stronger
guarantee), and `speech-box.env` is now in `.gitignore` by name so a stray copy
inside the tree is ignored too. Verified both ways. **No key value appears
anywhere in the repository, `bench/22/`, `docs/` or `deploy/`** — checked by
`git grep` and `grep -r` for each of the three values before every push.

### Making "no key file" mean "no key" rather than "broken command line"

Each unit reads the file with `EnvironmentFile=-`, optional, so a box without it
starts keyless rather than failing. Two of the three needed care:

- **Tier B carries no `--api-key` flag at all.** vLLM reads `VLLM_API_KEY` from
  the environment and filters an empty one out, so both states work with no
  conditional. `--api-key ${VAR}` would have left a flag with **no value** when
  the file is missing, and vLLM would have eaten the next argument as its key.
- **STT carries the whole flag in one variable**, `$STT_API_KEY_ARG`, unquoted,
  because NeMo-Speech.cpp has no environment variable for its key. systemd
  splits an unquoted `$VAR` on whitespace and yields zero arguments when empty.

**Verified with `systemd-run`, not assumed from the documentation:** key present
gives `argc=2` (`[--api-key]`, `[deadbeef]`); empty gives `argc=0`; unset
entirely gives `argc=0`. `systemd-analyze --user verify` is silent on all three
overlays.

`daemon-reload` was **not** run: it re-reads every user unit, and Parts A to C
touch none of the three. The linked overlays therefore still show their old
`ExecStart` to `systemctl show`; Part D reloads as its first step.

### The transfer

`bench/22/key-transfer.md`. **Neither box can reach the other over SSH** — this
box is refused by `gx10-1` (publickey), and this box's `authorized_keys` holds
exactly one key, Ryan's laptop's. So the brief's fallback is the live path: one
command on Ryan's laptop, `scp -3` between the two boxes, then `chmod 600` on
`gx10-1` because `scp` preserves neither mode nor ownership.

### One consequence worth naming

`run_server.py` is one of the three files `models.lock` records with a sha256,
and editing it made `check-models.sh --full` fail with "do not start them" —
the guard working exactly as designed. Its hash **and its size** were updated in
`deploy/models.lock`, `deploy/gx10-2/models.lock` and both places in
`deploy/models.md`, and the prose row that called the file "verbatim" no longer
does, because it is not. 76/76 files verify again. No unit's start was blocked in
the meantime: STT checks only `--label stt-`, and TTS checks the image id.

## Part D: the cutover, done

2026-09-07, 19:55Z to 20:04Z, engine by engine with `gx10-1`'s worker confirming
each before the next. Log: `bench/22/partD/cutover.log`. Times are UTC.

**The order was the planning session's revision, not the brief's**, and it came
from Part B's finding that every engine ignores a key until it is configured to
check one. So `gx10-1`'s brain restarted **first**, with all three keys, against
engines that were still keyless — harmless — and only then did each engine take
its own. The brief's order would have spent a fail-closed minute per engine.

| | | |
|---|---|---|
| 19:54:56Z | `gx10-1` | brain restarted with the three keys, MainPID 3629002 |
| 19:55:21Z | `gx10-2` | key file re-armed from `.pending`, `daemon-reload` |
| 19:55:59Z | | **Tier B** restarted → `/health` 200 at **t+157 s** |
| 19:59:49Z | `gx10-1` | brain's own `mind.intent` call succeeded, 123/37 tokens, 2.4 s |
| 20:01:04Z | | **TTS** restarted → `/health` 200 at **t+36 s** |
| 20:02:40Z | `gx10-1` | a real reply through the speak path: 77 chunks, first chunk 568 ms, 18.72 s of audio in 14.8 s |
| 20:03:34.9Z | | **STT** stopped → **10.25 s** → started → healthy, **12.48 s** total |
| 20:03:46.3Z | `gx10-1` | brain opened STT session 2, **1.41 s** after its socket dropped |

### Every engine refuses, and `/health` stayed open on all three

Verified from both boxes independently.

| | no key | wrong key | right key |
|---|---|---|---|
| Tier B `/v1/models` | 401 `{"error": "Unauthorized"}` | 401 | 200 |
| TTS `/v1/audio/speech` | 401 `{"error": "Unauthorized"}` | 401 | 200, 69,120 B of PCM |
| STT `/v1/models` | 401 `missing or invalid bearer token` | 401 | 200 |
| STT `/v1/realtime` upgrade | HTTP 401 | 401 | opens |

`/health` answered 200 without a key on all three, and `/metrics` on Tier B, so
task 19's readiness barriers and the units' own `ExecStartPre` gates were
untouched throughout. That was the requirement Part A set and it held.

The bodies are **not** uniform: Tier B and TTS return `{"error": "Unauthorized"}`
and STT returns its own envelope,
`{"error":{"code":null,"message":"missing or invalid bearer token","param":null,"type":"invalid_request_error"}}`.
The status is the contract; the body is each vendor's, and the TTS one matches
vLLM's only because this task wrote it that way.

### Which key form the WebSocket honours — the question Part A could not answer

**Both, independently.** Probed four ways from `gx10-2` and again across the LAN
from `gx10-1`, agreeing:

```
neither header nor query   HTTP 401
HEADER only                opens
QUERY only                 opens
both                       opens
wrong key, either form     HTTP 401
```

So the client sending both was **unnecessary**. Part A sent both because
`docs/api.md` says only "WebSocket clients *may* use `?api_key=`" and the
vendor's own playground uses the query parameter — guessing wrong would have
failed this cutover on the robot's live speech path, so both was the right call
under uncertainty. It is the wrong thing to keep now that the uncertainty is
gone: **header-only should replace it**, and that removes the caution in
`deploy/gx10-2/README.md` about the key reaching an access log if anyone ever
adds `--access-log`. Proposed rather than done mid-cutover.

### The STT restart costs the robot 1.4 s, not 12.5 s

This is the finding worth carrying forward, and it is the opposite of what this
task predicted.

The engine was down for **12.48 s** — a 10.25 s stop, which is the bound doing
exactly what task 21 measured (10.17 s), because the engine never closes its
sessions on a signal and `gx10-1`'s brain holds a long-lived socket so the
0.12 s no-client path is unreachable here.

But **the brain's ear was gone for 1.41 s**. The old engine kept the brain's
socket alive through the entire stop and only dropped it at the SIGKILL
(20:03:44.883Z, "no close frame received or sent"), and the brain reopened at
20:03:46.296Z. The engine's downtime and the robot's deafness are different
numbers, and only the second one matters. This task and its README both said
"about 12 s of no ear"; that was wrong, and it was wrong in the robot's favour.

Two things fell out of it that neither box was looking for:

- **The engine accepts a WebSocket upgrade ~0.7 s before `/health` returns 200.**
  Session 2 opened at 20:03:46.296Z; `/health` went 200 at 20:03:47Z. `/health`
  is a conservative readiness signal for this engine, not a tight one.
- **The brain's STT retry is a tight ~65 ms spin with no backoff** — twenty
  warnings and two push-failed tracebacks for mic frames in flight across 1.4 s.
  Harmless at this duration and not harmless at a longer one. `gx10-1`'s to cap.

## Files changed outside this task's list

| File | Change | Why |
|---|---|---|
| `brain/src/brain/app.py` | two `api_key=` kwargs for the voice clients, and `Config.tier_b_key` + the `TierConfig` kwarg for Tier B | the clients are inert without them; the Tier B half was added at the planning session's request after Part B reported it missing. One existing line was reformatted from one line to five to take the new kwarg — the only non-additive edit in this task |
| `deploy/models.lock`, `deploy/gx10-2/models.lock`, `deploy/models.md` | `run_server.py`'s hash and size | the brief told this task to edit that file; leaving four stale records of it would be worse |
| `.gitignore` | `speech-box.env` | so a stray copy inside the tree cannot be committed |

---

## Incident and cutover, 2026-09-08: the engines move onto the ConnectX-7,
## and Docker loses its NAT chains

Ryan opened the window at 01:42Z and confirmed it directly at 01:47Z. The
cutover is done — all three engines are on `192.168.200.2` and gx10-1's
brain has reconnected over the fabric — but it cost **29 minutes of no
voice**, for a reason that had nothing to do with the address change and
everything to do with a firewall reload nine minutes earlier.

### Timeline

| time (UTC) | what |
|---|---|
| 2026-09-06 23:30:32 PDT | `docker.service` started. It creates its `nat`/`filter` chains here and never rebuilds them except at daemon start |
| **01:38:10Z** | `nftables.service` started, **19 h after Docker**. `/etc/nftables.conf` began with `flush ruleset`, which wiped every table — including Docker's `nat` `DOCKER` chain |
| 01:38–01:48Z | The TTS container keeps serving. Its published ports also traverse the userland `docker-proxy`, which a flush does not touch. **It is already un-restartable and nothing shows it** |
| 01:42Z / 01:47Z | Window opened, then confirmed by Ryan directly |
| 01:48:04Z | `HEXAPOD_BIND_ADDR=192.168.200.2` committed (`bba2a6a`) |
| 01:49:20.138Z | `restart tier-b-vllm` |
| **01:51:19.914Z** | Tier B healthy on `192.168.200.2:8004` — **119.8 s**. The half of the cutover that worked |
| 01:51:28.655Z | `restart tts-qwen3-vc` |
| 01:51:28–02:03Z | **45 failed starts.** Each one also ran the unit's `ExecStartPre=drop-pagecache.py`, evicting **191.2 GiB** of page cache every few seconds |
| **02:03:17Z** | Loop stopped deliberately. `Result=signal`, `NRestarts=45` |
| ~02:1xZ | Ryan ran `sudo systemctl restart docker`, started `tts-qwen3-vc`, and amended `/etc/nftables.conf` |
| 02:20:16.837Z | `restart stt-nemo-speech` |
| **02:20:19.358Z** | STT listening on `192.168.200.2:18801` — **2.5 s** |
| 02:20:27Z | All three on the fabric, nothing on `10.0.0.46`, brain reconnected from `192.168.200.1` |

### Root cause

Identical on all 45 attempts:

```
docker: Error response from daemon: failed to set up container networking:
driver failed programming external connectivity on endpoint qwen3-tts-vc:
Unable to enable DNAT rule: (iptables failed: iptables --wait -t nat -A DOCKER
-p tcp -d 127.0.0.1 --dport 8013 -j DNAT --to-destination 172.17.0.2:8000
! -i docker0: iptables: No chain/target/match by that name. (exit status 1))
```

**The address in the failing rule is `-d 127.0.0.1`.** It is the *loopback*
publish, `-p 127.0.0.1:8013:8000`, which the unit carries unconditionally.
Docker never reached the fabric address. That single detail is what made the
obvious recovery wrong: the planning session's fallback was to set
`HEXAPOD_BIND_ADDR` back to `10.0.0.46` and restart, and **that would have
failed identically** while costing another cycle of the page-cache loop. It
was stopped for that reason.

`sudo -n iptables -t nat -S DOCKER` was not available to the worker (`sudo:
a password is required`), so the empty chain could not be shown directly;
the daemon's own error names it, and the two service timestamps above are
the corroboration.

### What this cost, and whose action caused what

The distinction matters for the fix, not for blame, and both halves are
true. **The flush at 01:38:10Z is what broke TTS**; from that moment the
container could not be recreated by anyone for any reason. **The restart at
01:51:28Z is what made it visible**, by destroying the last working
container. The box had been one restart away from silence for ten minutes
and nothing on it said so — no unit failed, no log line appeared, `/health`
answered 200 throughout.

That is the part worth keeping: a container that is running and a container
that can be started are different facts, and only the first one is
monitored here.

The 45-restart loop was stopped rather than left to reach systemd's limit
because each cycle called `drop-pagecache.py` over 191.2 GiB. `MemFree` was
**33.8 GiB** with **48.3 GiB** cached at 02:19Z, against 44.3 GiB free /
41.5 GiB cached mid-loop; it refills on its own and needs no action.

### The file change, and the standing rule

Ryan replaced the blanket flush with a scoped one:

```
#!/usr/sbin/nft -f
table ip hexapod
flush table ip hexapod
table ip hexapod {
  ...
```

Declaring the table before flushing it is the idempotent form — it makes the
flush safe on a first run when the table does not exist yet — and it now
touches nothing outside `table ip hexapod`, so Docker's chains survive a
reload.

**The standing rule, which outlives that fix:**

> **nftables on `gx10-2` is never reloaded while Docker is up without
> restarting Docker afterwards.**

The scoped flush removes the known trigger; it does not remove the class.
Anything that reloads the whole ruleset — a distribution package
postinstall, a `nft flush ruleset` typed by hand, a future edit that
restores the blanket form — takes Docker's NAT with it, and the symptom
appears later as a TTS unit that will not start, with an `iptables` error
that looks nothing like a firewall change made hours before. The same rule
is now in `deploy/gx10-2/README.md`.

### The measurement the cutover was for

The brain's STT socket, same engine and same audio, before and after.

| | Wi-Fi `10.0.0.46` (01:33Z) | fabric `192.168.200.2` (02:21Z) |
|---|---|---|
| `pmtu` | 1500 | **9000** |
| `cwnd` | 2 | **10** |
| `ssthresh` | 2 | **67065** |
| `retrans` | `0/11` (`bytes_retrans:22`) | **none reported** |
| `dsack_dups` | 2 | none |
| `rcv_ooopack` | 50 | none |
| TCP `rtt` | 19.374/19.096 ms | 6.6–7.1 ms |
| ICMP RTT | ~17 ms | **0.26 ms** |

The Wi-Fi path had a congestion window of **2 segments and an ssthresh of
2** — congestion control collapsed and staying collapsed, which is what
retransmission on a shared radio does to a long-lived stream. On the fabric
there are no retransmissions, no duplicate SACKs and no out-of-order
packets at all, and `ssthresh` is back to a number that means "nothing has
gone wrong yet".

One honest caveat on those figures: the TCP `rtt` of ~6.6 ms is not the
link's latency. It is measured from acknowledgements on a stream that is
almost entirely one-directional — the brain sends audio, the engine rarely
answers — so delayed acks dominate it. `ping` is the link measurement, and
that is **0.26 ms against ~17 ms**: a 65× improvement, on a path that also
stops competing with everything else on the radio.

### Rollback

`HEXAPOD_BIND_ADDR=10.0.0.46` in `deploy/gx10-2/box.env`, then restart the
three in order. **No firewall rule is involved on either address** — ufw was
disabled on 2026-09-07 and the nftables ruleset that replaced it does NAT
and MSS clamping only, with no filter table.

Two things about the rollback that this night established:

1. **It is not free and it is not automatic.** Nothing restarts STT when TTS
   restarts: the units gate each other on health at *start* only, so a
   running STT stays on the old address indefinitely. All three must be
   restarted by name. The planning session expected the chain to carry STT
   and it did not.
2. **The fabric remains the one link a person can unplug by moving the
   robot**, and the engines name one address. That objection was recorded
   before the move and is not answered by it — it is accepted, with the
   rollback above as the answer.

---

## Second incident, 2026-09-08 02:30–02:44Z: the box locked up and the cause
## was `mstflint`, not the speech engines

Ryan spoke to the robot and got no reply. `gx10-1` traced it here:
`192.168.200.2:8013` accepting TCP and answering nothing, two brain requests
established and unanswered, last success 02:31:39Z, and — before that — a
47 s reply reaching the Pi 32 s late with 487 of 2,237 chunks slow **on a
0.04 ms link**, read at the time as the TTS engine producing below real time.

**It was not a TTS fault and not a fault of the cutover.** The kernel had
already died.

```
Sep 07 19:30:36  Internal error: Oops: 0000000086000004 [#1] SMP
                 CPU: 9 PID: 988544 Comm: mstflint  Tainted: [O]=OOT_MODULE
                 pc : 0x0        lr : pci_bus_read_config_dword+0x8c/0x118
                   pci_read_config_dword
                   _vendor_specific_sem+0xc0/0x178 [mstflint_access]
                   mst_ioctl+0x1844/0x1cd8        [mstflint_access]
                 note: mstflint[988544] exited with irqs disabled
                 note: mstflint[988544] exited with preempt_count 1
```

`mstflint` was run against the ConnectX-7. Its out-of-tree
`mstflint_access` module called through a NULL PCI config accessor
(`pc : 0x0`) and the process was killed inside the kernel **with interrupts
disabled and a preempt count still held**. Nothing on that CPU could reach a
quiescent state again: RCU stalls began 70 seconds later, five soft lockups
followed on `rcu_exp_gp_kthr` (22 s, 48 s, … 127 s), and the shutdown path
itself timed out.

**Ryan reports, from the console: the desktop login spinning, and the power
button not shutting the box down. He hard-powered it off.** That is the same
lockup seen from the front, and it is why the reboot at 02:43:50Z is not a
clean one in the journal.

### Timeline against the symptoms

| time (UTC) | kernel | what the robot showed |
|---|---|---|
| 02:30:36 | `mstflint` oops, IRQs disabled, preempt held | — |
| 02:31:39 | | last successful TTS request |
| 02:31:46 | first RCU stall | |
| ~02:32 | | 8013 accepts TCP, answers nothing |
| 02:41:10–02:43:02 | five soft lockups, to 127 s | |
| 02:42:48 | `poweroff.target` times out | Ryan hard-powers off |
| 02:43:50 | boot | |
| **02:46:40** | | all three engines healthy on the fabric, **unattended** |

### What recovered by itself, and what that demonstrates

Nothing was restarted by hand. `tier-b-vllm`, then `tts-qwen3-vc` at
02:46:40Z, then `stt-nemo-speech` 46 s after it — the `ExecStartPre` health
gates sequenced the whole chain with nobody driving them. Read that next to
the previous section's finding that the gates do **not** re-sequence a
*running* unit: they order a cold start and nothing else, and both halves of
that are now observed rather than assumed.

Two other things survived and were meant to. The netplan drop-in brought
`192.168.200.2/30` back at MTU 9000 without help, which is what choosing
netplan over `nmcli` was for. And `nftables.service` started at 19:43:56 PDT
against Docker's 19:43:59 — three seconds earlier, so Docker's NAT chains
were intact and the TTS container started normally. The standing rule from
the first incident is about *manual* reloads, and boot is exactly the case
it does not need to cover.

### The evidence, and the piece of it that is gone

Full journal of the dead boot, too large for `bench/` under `CLAUDE.md`'s
5 MB rule:

```
~/bench-archive/22/gx10-2-lockup-20260908.journal.txt
2,403,597 bytes, 17,885 lines
sha256  f7b7d11c39ee6a999c55643112ae4bac58c800db67ff490fbb9ff4525185b52b
```

The kernel-only slice and the last 300 lines before the boot marker are in
`bench/22/lockup/` (352 KB) with a README naming the oops, the taint, the
timeline and this paragraph:

**There is no TTS container log for the hang and there cannot be.** The unit
runs `docker run --rm`, so the reboot destroyed the container and its logs;
`docker logs --tail 200 qwen3-tts-vc` at 02:45:09Z returned `No such
container`. Whether the engine was itself unhealthy before the kernel took
it down is now unanswerable. Making it answerable next time means a logging
driver that outlives the container, or dropping `--rm` — a change to
`deploy/gx10-2/tts-qwen3-vc.service` that was not made here.

### What it means for the pair bench

The gating question was whether the fault predates the night's work. **On
this evidence it does not**: the box had been up and serving since
2026-09-06 23:30 with no kernel fault, and the oops is at the first use of
`mstflint`.

That is not a clean bill of health, and it should not be read as one.
`mstflint` is the standard tool for exactly the firmware inspection the pair
bench wants, and on this kernel and this card it took the machine down the
first time it was used. **Until the lockup's own brief answers why,
`mstflint` should not be run on this box.**
