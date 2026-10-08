# Task 147: the two boxes talk over the LAN, not the fabric (gx10-2 first, then gx10-1)

**Boxes:** gx10-2 rebinds first; gx10-1 re-points and restarts after gx10-2's
message. **Written:** 2026-10-08 by the planning session. **Results:**
`docs/results/147-lan-not-fabric.md` (one file, a section per box).

## Ryan's words (2026-10-08, verbatim)

> "none of the models we host are split across the boxes, we could certainly
> get away with a standard 1GHZ LAN connection for most intercommunication?"
>
> "the network adapters consume an ambient 30w on each box, we could save 60w
> combined power draw between the two boxes with them disabled leaving each
> box only drawing 10w at idle instead of 40w each"
>
> "the boxes are back up and running, with the fabric cable removed. Both are
> connected to a small ethernet switch, with the robot and internet also on
> the switch"

## State this is written against

The fabric cable is GONE. Every address `192.168.200.x` is unreachable now, so
until this lands the brain cannot reach STT, TTS or Tier B and the robot is
deaf and mute. Nothing we run is split across the boxes; the inter-box traffic
is audio frames, text and short JSON. The fabric's `/30` was
`192.168.200.1` (gx10-1) and `.2` (gx10-2).

Where the fabric address lives (read 2026-10-08; re-read before use):
`deploy/gx10-2/box.env:22` `HEXAPOD_BIND_ADDR=192.168.200.2` (the speech and
Tier B units bind there); the brain's STT/TTS/Tier B URLs in gx10-1's
gitignored `~/.config/hexapod/brain.env`; `tools/quiet_gate.py:416,428`
`DEFAULT_STT`/`DEFAULT_TTS`; `deploy/speech-arm.sh` (already carries a LAN mode,
`10.0.0.46`, task 17 C.3); comments in `deploy/gx10-2/README.md`,
`deploy/models.md`, `deploy/qwen38-exl3-receive.sh`,
`deploy/qwen38-mia-recreate.sh`, `deploy/gx10-2/hexapod-1hz-sampler.py`,
`deploy/model-performance-d9d10/check_live.py`.

## Part A, gx10-2 FIRST

1. Read the box's LAN address from `ip -4 addr` on the interface that reaches
   the switch; record it and whether it is DHCP or static (a DHCP address can
   move: if it is DHCP, record that as a hazard for Ryan to pin at the router,
   RYAN-DECISIONS 47, and proceed with the address as it stands).
2. `deploy/gx10-2/box.env`: `HEXAPOD_BIND_ADDR` becomes the LAN address, with
   the date and this task beside the line; the comment's "200G fabric" wording
   becomes history. The bind rule stands: the ONE address the consumer is on,
   never `0.0.0.0`.
3. Restart the speech and Tier B units in dependency order (TTS `Requires`
   Tier B) and verify each `active` AND answering on the new address from this
   box: STT websocket, TTS `/health` or its equivalent, Tier B `/v1/models`
   with the 401-against-200 comparison (an engine up and unauthenticated is a
   different server). Record each with its command.
4. Confirm nothing still listens on `192.168.200.2` (`ss -ltnp` read for the
   address, not for pids), and that the fabric interface is DOWN. Do NOT
   disable the adapter in software or touch its driver or power state: that is
   RYAN-DECISIONS 47, his call.
5. Message gx10-1 ONE line: "speech bound at <addr>: STT ws://<addr>:18801,
   TTS http://<addr>:8013, Tier B http://<addr>:<port>, all answering at
   <date -u>". That message is gx10-1's gate.

## Part B, gx10-1, AFTER gx10-2's message

1. In `~/.config/hexapod/brain.env` replace every `192.168.200.2` with the
   address from gx10-2's message (the three service URLs and anything else
   that carries it; grep the file for the string and print the KEY NAMES
   only, never the values, since the file holds secrets). Date and task beside
   each line.
2. `tools/quiet_gate.py`: `DEFAULT_STT` and `DEFAULT_TTS` move to the new
   address (or better, read them from `brain.env` the way Tier A's port is
   read from the engine's argv, with no default; the owner chooses and
   records why). `deploy/speech-arm.sh`'s fabric lines become history with the
   date. Tests driven; the four gates on a worktree; the push by the standing
   rules.
3. Gated brain restart (`tools/quiet_gate.py --window-seconds 900` with the
   new STT/TTS URLs so clause 4 probes the right address; the gate's own
   output is the proof it did). Step line as always: knobs read from the
   child's environ (`BRAIN_GAZE_POLICY=0`, `BRAIN_SOCIAL_MOMENT=0` stay as
   they are), first minute's ERROR/WARNING counts, `history_reseed` lag, and
   the FIRST VOICE TURN after the restart: Ryan is at the robot, so the first
   turn's STT and TTS latencies are read off the ledger and compared with the
   fabric figures in `docs/rules/turn-latency-invariants.md` (eos-to-first-
   heard about 3.1 s before). A rise of more than ~50 ms on the wire is a
   finding, not an expectation.
4. Perception: nothing of perception's crosses the fabric except Tier B's
   gist calls through the brain's gateway; confirm from the perception env
   (key names only) and restart it only if it carries the address.
5. The Pi: the robot was already on the LAN; confirm the head link and the
   camera's 200 after the brain restart, nothing more.

## Not in this task

Disabling the fabric adapters in software (RYAN-DECISIONS 47). The sweep of
historical comments naming the fabric in `docs/results/` (they are records).
Any re-arm of the social knobs (brief 146).

## Done

Results 147 with: the address and its DHCP/static state; each unit's bind and
answer with its command; the brain's step line; the first voice turn's
latencies against the fabric's; `ss` showing nothing on `192.168.200.x`. One
report per box, at done.
