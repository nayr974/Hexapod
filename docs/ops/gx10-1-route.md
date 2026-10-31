# gx10-1 over the route: the operator's hand

From 2026-10-31 there is ONE developer session, on gx10-2 (Ryan, decision 134: *"let's set that up"*). Everything that must happen ON gx10-1 is now one `ssh ryan@192.168.88.1 '<command>'` from an agent that has never run here. **The address, not the name:** `gx10-1` does not resolve on gx10-2 (`getent hosts gx10-1` is empty, and it is in no `/etc/hosts`), and the standing permission Ryan granted is written against the address (`Bash(ssh ryan@192.168.88.1:*)`), so the name form both fails to resolve and falls outside the rule. Every command below is verbatim from gx10-1's own session history of 2026-10-30/31, each with the one thing that goes wrong. **Measured here** means read on gx10-1 at 2026-10-31 02:3xZ by the command beside it.
## 0. Where things live
- **Units** in `~/.config/systemd/user/`: `brain`, `perception`, `tier-a-vllm`, `tier-b-vllm`, `stt-nemo-speech`, `tts-qwen3-vc`, `hexapod-logrotate.{service,timer}`, `night-read-212.{service,timer}` — installed from `deploy/*.service` by `make units-install`. A detached unit (`systemd-run --user --unit=<name> --collect`) lives in `/run/user/1000/systemd/transient/` and does not survive a boot.
- **No pidfiles exist.** `find /run/user/1000/hexapod ~/.local/state/hexapod ~/.local/share/hexapod -name '*.pid' | wc -l` prints `0`, exit 0 (**measured here**; widen it to `/run/user/1000` and it exits 1 on systemd's own `inaccessible/dir`, which is the warning and not a hit). A process is resolved from its unit's `MainPID`, then §1's `pgrep -P`; never by pattern, never by position in a listing.
- **Runtime** `/run/user/1000/hexapod/`: `store.sock`, `frame.jpg`, `faces.json`, `speech-onset.json`. `brain.service` OWNS this directory (`RuntimeDirectory=hexapod`), so the brain's STOP deletes it and the socket in it — which is why §1 is a tool and not two `systemctl` words.
- **Logs** `~/.local/state/hexapod/log/`: `brain.log`, `perception.log`, one per engine unit, rotated daily (`.1`, `.2.gz`…). **Store** `~/.local/share/hexapod/hexapod.db` (plus `-wal`, `-shm`). **Env** `~/.config/hexapod/brain.env`, the secret store — never read, echoed, grepped, sourced or put on a command line; §4 is the only way in.
- **A `--collect` unit's verdict is read from ITS LOG, never `systemctl show`.** A unit reported `Result=success ExecMainStatus=0` this week while its own watcher reported exit 98: `show` answers about the wrapper, the log answers about the work.
## 1. The pull-and-restart that publishes a landing
NOTHING is ever committed or edited in the live tree; it receives commits by `git pull` alone.
```
cd /home/ryan/Repos/Hexapod && git pull --ff-only -q 2>&1|tail -1; git log --oneline -1; git status --porcelain | head -3
/home/ryan/Repos/Hexapod/.venv/bin/python tools/restart_ordered.py 2>&1 | tail -8; echo "rc=$?"
```
The tool restarts the brain, waits for a store server that **takes a call** on `store.sock` (not a file test, not `is-active`), then restarts perception. Never `systemctl --user restart brain.service perception.service` in one command: perception then starts inside the window where the socket does not exist, connects once, and ticks healthily into a log-only sink.
- **Trap — the brain's `MainPID` is the `uv` LAUNCHER.** The real child, and the only subject a knob or port read may use, is `LP=$(systemctl --user show -p MainPID --value brain.service); CH=$(pgrep -P "$LP" | head -1)`. Read `/proc/$CH/environ` for ONE name and print that name's presence, not the file.
- **Trap — a key in `brain.env` is INERT until a restart**: the app binds `os.environ.get` at construction, so §4's write changes nothing live until this section runs.
- **Trap — perception's own restart ~1.2 s later is what produces the first-minute gaze warnings** (`gaze relay: stale`, `the document seq went backwards … perception restarted`). Expected at every boot, not a regression.
## 2. The boot's first-minute WARNING and ERROR counts
Bound on the **parsed leading timestamp**. Never a grep, never a line offset: `awk '$0 >= "2026-10-31 01:14:56"'` orders uvicorn's untimestamped lines (`ERROR:    Cancel …`) against a date, and that instrument has produced artefacts here.
```
python3 /home/ryan/.local/bin/hexapod-bootcount.py "2026-10-31T01:14:56Z"
```
It takes one or more ISO boot stamps; each window is `[stamp, +60 s)`, and a line with no stamp of its own inherits the last parsed one — which is what keeps uvicorn's two-line shutdown pair in the same window as the logger line beside it.
- **Trap — the stamp must be UTC-qualified.** `"2026-10-31 01:14:56"` raises `TypeError: can't compare offset-naive and offset-aware datetimes` (**measured here**, both forms run).
- **Trap — the OUTGOING child's shutdown lands inside the NEW boot's window, and it is THREE ERROR lines, not one.** The last three restarts each read `WARNING 5 ERROR 3` (**measured here**, 2026-10-30T22:17:46Z, 2026-10-31T01:14:51Z, 2026-10-31T03:14:38Z). One event, three lines, all from the dying child: uvicorn's `Cancel 1 running task(s)`, an `Exception in ASGI application` terminating in `CancelledError: Task cancelled, timeout graceful shutdown exceeded` with no frame of ours, and our `shutdown did not finish inside its 3.0 s budget`. Name the lines and their PID, never the count: the count moves with whether a connection was still open at the stop.
  - **The bound on that reading, and it is what keeps it honest.** The three restarts above were characterised; the other ten in the log were not. `brain.log` holds **13** `shutdown did not finish` lines against only **3** `Exception in ASGI application` lines, so the triple is NOT universal across the log — most of those thirteen stops closed with no connection open and produced fewer lines. This is why the rule is to name the lines and their PID: that form holds whether the stop produced one line or three, and a count does not.
  - **Not a finding — `mind: mind_propose is not registered either`, at every boot.** It is brief 173's detector working as built (`loop.py:1832` documents it): `mind_propose` is armed only by an `act` verdict in `tick_appraise`, and `superseded_jobs()` removes `mind_appraise` under `BRAIN_SOCIAL_MOMENT=1`. The orphan is the knob's design and the WARNING is the instrument announcing it.
- **It is an INSTRUMENT, not a landing.** Installed at the path above (`sha256:f875d1fb7e27`) and **not on origin**: a new `tools/` file is a code path, so `union_check` answers exit 3 and it cannot ride a docs push. Land it under `tools/` when a code span with a receipt is open.
## 3. The quiet gate
Run it **bare**, capture `$?`, branch on that. Never inside a pipeline: `gate | grep && restart` tests `grep`, and it has defeated a real SHUT.
```
/home/ryan/Repos/Hexapod/.venv/bin/python tools/quiet_gate.py --window-seconds 900 > "$OUT" 2>&1; rc=$?; echo "GATE EXIT $rc"; grep -E '^CLAUSE|^GATE ' "$OUT" | head -8
```
Exit 0 is OPEN, non-zero is SHUT; it restarts nothing and writes nothing. Five clauses: (1) no non-terminal turn in the window; (2) no engine-side ERROR run since the engine last began SERVING; (3) Tier A answers `/v1/models` 200 at the port the engine is actually serving; (4) STT and TTS each answering one request; (5) Ryan's own quiet since his last turn — **waived by default, courtesy 0 s**, by his 2026-10-03 ruling. Clause 5 is still read, still printed and can still FAIL; `--courtesy-seconds 600` is the way back if he ever asks for it.
## 4. `brain.env`: one key, one line
```
python3 /home/ryan/Repos/Hexapod/tools/brain_env_set.py BRAIN_MIND_ACTIVITIES_MUSIC 0 --dry-run
python3 /home/ryan/Repos/Hexapod/tools/brain_env_set.py BRAIN_MIND_ACTIVITIES_MUSIC 0
```
Dry run, then write; any syntactically valid key. A key whose last segment is credential-shaped — `_TOKEN`, `_KEY`, `_SECRET`, `_PASSWORD`, `_URL`, matched case-insensitively — is settable only with an explicit `--secret`, under which the value is **never echoed**: the tool prints `sha256:<first 12 hex>`, so a rotation is verified as matching without the secret entering a transcript. It refuses a key that already appears twice and names BOTH line numbers rather than guessing systemd's positional precedence; it refuses a symlink; it writes atomically; exactly one line moves.
- **Trap — writing is not applying**: §1's restart is what makes the value live.
- **Permission — and the narrow rule this file used to ask for is SUPERSEDED.** Ryan granted gx10-1's session a standing rule naming this tool by path. This file previously said gx10-2 needed its own per-tool equivalent; it does not. Offered that narrow rule on 2026-10-31 he struck it — *"it's gap, I don't want that narrow scope. I want you to own all commands agaisnt gx10-1"* — and added the standing rules himself: `Bash(ssh ryan@192.168.88.1:*)`, `Bash(scp:*)`, `Bash(ssh-keyscan 192.168.88.1:*)`. So every command on this route, this tool among them, is already covered from gx10-2's side. A reader following the old note would add a redundant rule and, worse, conclude the scope is narrower than it is.
## 5. The store, read-only
```
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
sqlite3 -cmd ".timeout 5000" "$DB" "SELECT json_extract(json,'\$.event'), COUNT(*) FROM ledger WHERE source='social' AND ts >= '2026-10-31T00:00:00' GROUP BY 1;"
```
**NEVER `Store.open`** — it takes the write lock the live brain holds.
- **Trap — every `ledger` query carries an explicit `source=`.** Without one it full-scans **3,827,971 rows** (`SELECT COUNT(*) FROM ledger`, **measured here** 02:37Z).
- **Trap — `turns` `role='user'` is NOT Ryan**; it is a speaker label. His population is `source IN ('voice','web')`, with bench sessions excluded first.
## 6. The Pi's way back
The app route first, from gx10-1 (`192.168.88.2` is the Pi, `:8000` the daemon):
```
B=http://192.168.88.2:8000
curl -s -o "$OUT/stop.json" -w '%{http_code}' --max-time 20 -X POST "$B/api/apps/stop-current-app"
curl -s --max-time 6 "$B/api/apps/current-app-status"   # poll until state is neither running nor stopping
curl -s -o "$OUT/start.json" -w '%{http_code}' --max-time 30 -X POST "$B/api/apps/start-app/body"
```
A 400 on stop can still take effect; **the status poll is the only truth**, never the HTTP code. `GET http://192.168.88.2:8765/status` is permitted; a frame body is never fetched. Only when the app route is exhausted, the ONE root command, from gx10-1's own Pi login — and no other `sudo` by any route, on any box:
```
ssh -o BatchMode=yes -o ConnectTimeout=8 pollen@192.168.88.2 'sudo -n systemctl restart reachy-mini-daemon; echo "restart rc=$?"'
```
- **WHAT HAPPENED 2026-10-30, and it is the end of the route.** The app route was exhausted because the daemon's lock wedged: stop answered 400 *"No app is currently running"* while start answered 400 *"An app is already running"*. The one root command returned *"Job for reachy-mini-daemon.service canceled"*. The Pi then dropped off the network — it answered ping while 8765, 8000 and 8080 all refused — and **Ryan power-cycled it**; the app was back at 07:45Z. **Physical steps are his.** Past the root command the answer is a message to Ryan, never another attempt.
## 7. What runs on its own — DISARM NOTHING
```
systemctl --user list-timers --all --no-legend
crontab -l
```
**Measured here** 02:36Z: `read341.timer` next elapse **2026-10-31 11:50:00 UTC** — a transient unit (`read341.service`) carrying brief 341's read after the nightly window closes at 11:45Z; `hexapod-logrotate.timer` daily around 03:3xZ; `night-read-212.timer` and `launchpadlib-cache-clean.timer` also present. None of these is stopped, masked or re-stamped from the route.
- **Finding — there is no user crontab on gx10-1.** `crontab -l` answers `no crontab for ryan` (**measured here**). The hourly recurrence is not a cron line: it is the brain's own in-process scheduler, whose fire grid is a **wall-clock divisor on `jobs.timezone`** and not an interval, so `*/3` is not "every three hours". Read the grid from the config, and read a job's liveness from the running child's `/health`, never from `last_status`.
## 8. The SSH grant — THE KEY IS ON ORIGIN, THE INSTALL IS GX10-1'S
The key is installed **from the repo** (`deploy/gx10-2/id_ed25519_gx10_2.pub`) and **never from a peer message**; the repo copy is checked against the text gx10-2 sent, as two readings of one key. 347 has now landed that file, so **the install is unblocked and is gx10-1's step, not gx10-2's**: `~/.ssh/authorized_keys` has still not been touched. No key material, public or private, is reproduced in this file.

`tests/deploy/test_gx10_2_route_key.py` is the third reading of the same key, and the only one that runs unattended: one line, ED25519, the blob's own embedded algorithm name checked against its label, the fingerprint pinned, and a scan proving no private half was ever committed. A swapped blob — the one edit to that file that would hand the route to a different holder — passes every shape check and fails only the pinned fingerprint.

**What gx10-2 proved from its side before the install, and what it could not.** Dialling `ssh ryan@192.168.88.1 hostname` with the pinned host key and `StrictHostKeyChecking=yes`, `sshd` answered and its host key **matched** (`Host '192.168.88.1' is known and matches the ED25519 host key`), so the far end is the box gx10-1 read its own key on. The route key was then offered and refused — `Permission denied (publickey,password)` — which is the correct and expected answer while no authorized line exists. So the **host** end of the trust is verified and the **key** end is not yet granted; `hostname` cannot print until gx10-1 installs from the file above.

When it is installed, the line carries **`from="192.168.88.3"`**, written out in full here because a restriction nobody can read is a restriction nobody can verify. `192.168.88.3` is gx10-2 on the lab LAN.

**The host key, beside the `from=` line, because the two together are the whole shape of the trust.** gx10-1's ED25519 host key is `SHA256:2tJO+DmA0HeG5UmWiOKDwUytXBqFd0jXwmlfJGiOLy8`, read on gx10-1 itself. The key says **who may connect**; the host key says **what they are connecting to**; with both written here a reader can check either end without asking either box. (A fingerprint is a digest, not key material — the sentence above still holds: no key, public or private, is reproduced in this file.) gx10-2 pins this into `~/.ssh/known_hosts` from gx10-1's reading and never from `ssh-keyscan`, because a scan asks the unverified host to introduce itself and then records whatever answers.

**`sshd` listening on `0.0.0.0:22` is OUT OF SCOPE of CLAUDE.md's SECRETS bullet (`CLAUDE.md:58`), and a reader should not file it as a violation.** That bullet — *"A server binds to its consumer's one address, never `0.0.0.0`"* — has as its subject a server **we write and deploy**, and the hazard it names is an unauthenticated listener of ours reachable from an address nobody chose. Two independent grounds put `sshd` outside it, each sufficient alone: (1) it is the **distro's** daemon, not ours — we do not write it and we do not configure its bind; (2) it is **key-authenticated**, so it is not the unauthenticated listener the rule is about, and after 347 it is narrowed further still by `from=`.

**And `from=` restricts the SOURCE, not the interface — the distinction that makes the wide bind harmless.** gx10-1 has a second address, `10.0.0.44` on `wlP9s9`, on a different subnet, so `sshd` answers there too. The key still accepts only a connection **originating** at `192.168.88.3`. The wide bind widens where the daemon can be **reached**; it does not widen what the key **accepts**. The corollary is the one operational fact on this page that is easiest to get backwards: **because the host answers on every interface, the address you dialled is not evidence about which box replied — the host key is.** Pin it first, and read `hostname` second.

**The shape these three corrections share**, worth naming because it will recur: each was a figure published without the thing that identifies its subject — an address without which box it belongs to, a bind without the writer's intent, and an ERROR count without which child produced it. A number is not a reading until its subject is named beside it.

**What it restricts to, and what the grant does NOT permit.** The key is accepted only for a connection originating at `192.168.88.3`. It does not permit a connection from the Pi (`192.168.88.2`), from gx10-1 itself (`192.168.88.1`), or from any address off that subnet — the private key is unusable from anywhere else. It does not grant `sudo` on gx10-1: the only root command on this route is the Pi's in §6, run on the Pi over gx10-1's own Pi login. It does not grant gx10-2 any right to commit or edit in gx10-1's live tree (§1), nor to read `brain.env` (§4 is the whole of the env surface), nor to disarm anything in §7. `restrict,pty` is lifted only to the extent §1's restart needs, and the narrowing is tested from gx10-2's side before it is tightened.
