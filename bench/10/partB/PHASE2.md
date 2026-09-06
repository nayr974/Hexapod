# Task 10 Part B — phase 2 checklist

Phase 1 (this bench directory's `01-deploy-token.txt`) put the token on both
machines and on the robot, and left the brain **not restarted**: other agents
were mid-edit in `brain/src/brain/gateway_voice/` and `brain/src/brain/turn/`,
so `brain.service` is still running the process that loaded `BRAIN_TOKEN=""`
and therefore still accepts every `/robot` connection. The robot is already
sending `Authorization: Bearer <token>`; the brain simply is not looking.

Phase 2 is the restart and the four verifications that follow it. Run the
steps in order; each one records into `bench/10/partB/`.

Standing rules that apply throughout: **never print a token value**; the robot
app may restart without coordination (Ryan, 2026-09-06);
`export PATH=$HOME/.local/bin:$PATH`.

---

## 0. Preconditions (check, do not assume)

```bash
# Both halves of the pair exist and match. Lengths only.
python3 - <<'PY'
import pathlib, re
cfg = pathlib.Path.home() / ".config" / "hexapod"
g = lambda f, k: (re.search(rf"(?m)^{k}=(.*)$", (cfg / f).read_text()) or [None, ""])[1]
b, v, r = g("brain.env", "BRAIN_TOKEN"), g("brain.env", "BRAIN_VOICE_TOKEN"), g("robot-secrets.env", "REACHYD_TOKEN")
print(f"BRAIN_TOKEN len={len(b)}  BRAIN_VOICE_TOKEN len={len(v)}  REACHYD_TOKEN len={len(r)}")
print("body pair matches:", b == r and bool(b))
print("voice token is a different secret:", v != b)
PY

# The robot is on the new .env (length only, over ssh, read-only).
ssh -o BatchMode=yes -i ~/.ssh/id_ed25519 pollen@10.0.0.43 \
  "awk -F= '/^REACHYD_TOKEN=/{print \"robot REACHYD_TOKEN len=\" length(\$2)}' \
   \$(ls -d /venvs/apps_venv/lib/python3.*/.env | head -n1)"

# make test / make lint are green on the merged tree (the other agents' work
# in brain/turn/ and brain/gateway_voice/ must have landed first).
make lint && make test
```

Expected: three lengths of 43, `body pair matches: True`,
`voice token is a different secret: True`, robot `len=43`.

## 1. Scrub the historical log, then restart the brain

**What phase 1 measured, so you know what "clean" has to remove.** As of
2026-09-06T08:35Z the live `brain.log` holds **36** `?token=` lines in clear
text and **0** masked ones (`bench/10/partB/01-deploy-token.txt`, FINDING 1) --
the voice token, on the query carrier, from the process that started
06:14:10Z. `brain.app.mask_secrets` masks such a line correctly when called by
hand, so the fault is in *installation*, not the regex; `brain/src/brain/app.py`
was edited at 08:28:58Z by another agent after that process started, so the
restart below is the first honest test of it. If step 5's grep is still dirty
*after* the restart with only new lines, the mask is not surviving uvicorn's
`dictConfig` on the second (18800) listener and that is a Part B finding to
write up, not something to paper over with a second scrub.

Do the scrub **while the brain is stopped**. `sed -i` replaces the inode; a
running brain holding an append fd on the old one would keep writing there and
those lines would be lost. And do not leave a `sed -i.bak` backup: the backup
would hold the very clear text being removed.

```bash
mkdir -p bench/10/partB
systemctl --user stop brain

LOG=~/.local/state/hexapod/log/brain.log
# The task 09 command (bench/09/partD/06-rollforward.txt:8, 05-rollback.txt:16).
# It catches the QUERY carrier, which is the only shape a token can take in
# these logs: the voice client appends ?token=, and the Pi's /robot client
# sends the header only, which uvicorn does not log.
python3 - "$LOG" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1])
before = p.read_text(errors="replace")
after = re.sub(r"([?&])token=[A-Za-z0-9_.:@+~-]+", r"\1token=<masked>", before)
p.write_text(after)                       # same inode: truncate + rewrite
print(f"{p}: {len(before.splitlines())} lines, "
      f"{len(re.findall(r'[?&]token=[A-Za-z0-9_.:@+~-]+', before))} query tokens masked")
PY

systemctl --user restart brain
sleep 20 && curl -s --max-time 5 http://127.0.0.1:18792/health
```

Record the scrub line count and the `/health` body to
`bench/10/partB/02-brain-restart.txt`. `/health` answering means the prefix
warm (Part A.3) finished and `install_token_masking` is installed for this
process (`brain/src/brain/app.py`).

## 2. The robot reconnects, with the token

The Pi's `BrainTransport` reconnects on its own backoff; nothing needs to be
restarted on the robot.

```bash
# Both sockets back, from the brain side.
ss -tn | grep -E '18792|18800'

# The brain's own connect lines (masked, and there is nothing to mask on this
# path: the Pi sends the header, which uvicorn does not log).
tail -n 200 ~/.local/state/hexapod/log/brain.log | grep -E 'robot .* connected|voice: '
```

Expected: two ESTAB lines to `10.0.0.43`, one on 18792 and one on 18800, and a
`robot <id> connected to session reachy` line dated after the restart. Task 09
and 10 Part A measured the timing: the body socket returns ~35–45 s after an
app restart; after a *brain* restart the Pi's backoff decides, so allow up to
30 s (`_RECONNECT_MAX_S`, `brain_bridge.py:52-53`).

From the Pi's journal, read-only:

The Pi app runs under the daemon, not a user unit, so `journalctl --user`
returns nothing (phase 1 tried it). The unit is `reachy-mini-daemon.service`,
as task 09 used:

```bash
ssh -o BatchMode=yes -i ~/.ssh/id_ed25519 pollen@10.0.0.43 \
  "journalctl -u reachy-mini-daemon.service -o short-iso --since '-12 min' \
   --no-pager | grep -iE 'braintransport|brain bridge|18792' | tail -12"
```

Expected: `BrainTransport reconnected to ws://10.0.0.42:18792/robot`
(`brain_bridge.py:246`) or `connected to` (`:122`). **The header is not
logged** — do not go looking for the value; the connect line is the evidence.
The Pi's clock is BST (`+01:00`), so its `09:xx+01:00` is the brain's `08:xxZ`.

Record to `bench/10/partB/03-robot-reconnect.txt`.

**If instead you see a connect every second**, the two halves have drifted:
the brain accepts the socket and closes it 4401, the Pi's `_open()` therefore
*succeeds*, its backoff resets to 1 s, and it loops forever
(`00-token-carriers.md` section 4b). Fix the pair, do not chase the log.

## 3. The bare connect from a third host is refused

The robot is the third host: a different machine from gx10-1, already reachable
over ssh. Stdlib only, because the two refusal shapes are only distinguishable
at the wire — a pre-accept refusal is an HTTP 403, a post-accept refusal is a
101 followed by a close frame carrying 4401, and `/robot` must be the second
(`docs/contracts/body-protocol-v1.md` section 1).

The script is committed at **`bench/10/partB/bare_connect_probe.py`**. It is
already syntax-checked and was run against the open brain in phase 1 (it
printed `status: 101` / `no close frame` / `VERDICT: accepted`, the correct
answer for a brain with no token loaded).

```bash
# (a) NEGATIVE: no credential. Exits 0 only if the shape is 101-then-4401.
ssh -o BatchMode=yes -i ~/.ssh/id_ed25519 pollen@10.0.0.43 \
    python3 - < bench/10/partB/bare_connect_probe.py

# (b) POSITIVE control, one flag apart. The token is read from the robot's own
#     .env INSIDE the remote python, so it never reaches a command line or a
#     shell history on either box.
ROBOT_ENV=$(ssh -o BatchMode=yes -i ~/.ssh/id_ed25519 pollen@10.0.0.43 \
    'ls -d /venvs/apps_venv/lib/python3.*/.env | head -n1')
ssh -o BatchMode=yes -i ~/.ssh/id_ed25519 pollen@10.0.0.43 \
    "python3 - --token-from '$ROBOT_ENV'" < bench/10/partB/bare_connect_probe.py

# (c) And once from gx10-1 itself, so the record has both vantage points.
python3 bench/10/partB/bare_connect_probe.py
```

Expected:

```
(a)  status: HTTP/1.1 101 Switching Protocols
     close:  code 4401
     VERDICT: refused post-accept with 4401 -- contract shape, as required
(b)  status: HTTP/1.1 101 Switching Protocols
     no close frame; first bytes: 81…            (a converge frame)
     VERDICT: accepted (101, no close frame)
```

A `403` in (a) would mean someone moved `/robot` to the voice path's
pre-accept refusal — that is a contract change, not a pass. Record verbatim to
`bench/10/partB/04-bare-connect.txt`.

Note that a refused connect is nearly silent in `brain.log`: `hub.register`
runs *after* the auth check, so only uvicorn's `"WebSocket /robot" 101` line
appears. Count refusals at the client, not in the log.

## 4. The voice socket still opens, on its own token

`BRAIN_VOICE_TOKEN` is a different secret and was not touched. The trap to
prove absent: `gateway_voice/config.py:103` resolves
`token = BRAIN_VOICE_TOKEN or BRAIN_TOKEN or None`, so if the voice token were
ever cleared, the new `BRAIN_TOKEN` would silently become the voice token and
the Pi's `CORTEX_AUTH_TOKEN` would stop matching.

```bash
ss -tn | grep 18800                       # ESTAB to 10.0.0.43
grep -E 'voice: ' ~/.local/state/hexapod/log/brain.log | tail -5
```

Expected: an established connection on 18800 and a `voice: socket ... session`
line after the restart. If the voice socket is the one that broke, that is the
fallback firing — check `BRAIN_VOICE_TOKEN` length in `brain.env` first.
Record to `bench/10/partB/05-voice-socket.txt`.

## 5. Prove no token value survives in any log

Grep **by value**, read from the env files, never printed. Three values are
checked, including the voice token that task 09's finding put in clear text.

```bash
python3 - <<'PY'
import pathlib, re
cfg  = pathlib.Path.home() / ".config" / "hexapod"
logs = pathlib.Path.home() / ".local" / "state" / "hexapod" / "log"
vals = {}
for fname, key in (("brain.env", "BRAIN_TOKEN"),
                   ("brain.env", "BRAIN_VOICE_TOKEN"),
                   ("robot-secrets.env", "REACHYD_TOKEN")):
    m = re.search(rf"(?m)^{key}=(.*)$", (cfg / fname).read_text())
    if m and m.group(1).strip():
        vals[key] = m.group(1).strip()
files = sorted(p for p in logs.rglob("*") if p.is_file())
print(f"scanned {len(files)} files under {logs}")
bad = False
for key, value in vals.items():
    hits = {}
    for p in files:
        n = p.read_text(errors="replace").count(value)
        if n:
            hits[p.name] = n
    bad |= bool(hits)
    print(f"  {key} (len {len(value)}): " + ("CLEAN" if not hits else f"FOUND {hits}"))
print("VERDICT:", "clean" if not bad else "A TOKEN VALUE IS STILL IN A LOG")
PY
```

Also worth one pass over the systemd journal, same way:

```bash
journalctl --user -u brain --no-pager | python3 -c '
import sys, pathlib, re
cfg = pathlib.Path.home()/".config"/"hexapod"
v = [m.group(1) for f, k in (("brain.env","BRAIN_TOKEN"),("brain.env","BRAIN_VOICE_TOKEN"))
     if (m := re.search(rf"(?m)^{k}=(.*)$", (cfg/f).read_text())) and m.group(1)]
t = sys.stdin.read()
print("journal:", "clean" if not any(x in t for x in v) else "A TOKEN VALUE IS IN THE JOURNAL")'
```

Expected `VERDICT: clean` and `journal: clean`. Record both to
`bench/10/partB/06-log-grep.txt` — the output has no value in it, so it can be
pasted into the results file as is.

If a hit appears in `brain.log`, re-run the step 1 scrub (the brain must be
stopped for it) and re-check. A hit in `tier-a-vllm.log` or `tts-qwen3-vc.log`
would be new and worth a finding: nothing should carry these tokens there.

## 6. Write it up

Fill `### Phase 2` in `docs/results/10-turn-latency-and-hardening.md`, under
the `## Part B` heading whose `### B1–B2 phase 1` subsection is already there,
and replace the `### Phase 2 _(pending)_` placeholder. What it must contain:

- the restart time and the `/health` body;
- the reconnect evidence from both sides, masked;
- the probe output verbatim for (a) and (b), and the sentence that `/robot`
  refuses **post-accept with 4401**, not with an HTTP 403 — with the cost
  recorded: a mismatched Pi reconnects at 1 Hz forever, and the contract
  keeps the shape anyway;
- the scrub count and the two `clean` verdicts;
- Part B's acceptance line: the token is required on `/robot`, the robot
  reconnects with it, a bare connect is refused, the log grep is clean.

Then the Part B follow-up for Ryan, already in the brief's "Ryan's parts":
consider stopping the old reachyd on the Mac, which still accepts the robot's
body socket with no credential at all.
