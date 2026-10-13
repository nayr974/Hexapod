#!/usr/bin/env python3
"""TASK 152 item 3: the re-arm's step line, as a script gx10-1 runs.

**WHAT IT IS FOR.** Both head knobs have been 0 since 2026-10-09T16:13:15Z. The
last re-arm (2026-10-08 08:04Z) was read on counters that had no surface and
ended in a mitigation; the one before it was taken believing
`BRAIN_GAZE_POLICY=1` enabled face tracking, and it installed Explore and made
the head worse for 36 minutes. So the arming read is a SCRIPT rather than a
paragraph: it reads every quantity in one invocation, prints each key with its
type, and exits non-zero naming the clause that failed.

**STDLIB ONLY, AND IT IMPORTS NOTHING FROM `brain`.** gx10-1 runs it in its own
window, possibly from a worktree, possibly with the brain mid-restart. A script
that imported the package it is measuring would be measuring its own tree
rather than the running process -- the fault 160 found in its own census line,
one layer up.

**IT TAKES TWO SAMPLES, BECAUSE "CLIMBING" IS A DERIVATIVE.** `passed` is a
cumulative counter on the policy driver; a single read cannot show it moving,
and `reaching.pair.open` is a delta over a window whose length nobody chose.
Two reads `--interval-s` apart in one invocation is the smallest honest form of
"frames are reaching the body", and it is the same reason a rest-rate window
needs the counter flat across two reads before it is called stopped.

**THE PATHS WERE MEASURED FROM THE WRITERS ON 2026-10-13, NOT TAKEN FROM THE
BRIEF.** Brief 152 item 3 named four that do not exist: `plainer` is at
`.answerer.plainer`, `views_held` and `period_s` are under `.moment`, and
`hold_offers` is not on the social block at all -- it is the RELAY's counter at
`body.gaze_relay.counters.hold_offers`. Every path below is asserted present
and NAMED WHEN MISSING: a `.get()` chain that silently yields None cannot tell
"not published" from "no value", which is the fault `/health`'s own readers
have paid for four times.

**THE THIRD CLAUSE IS NOT WHAT THE BRIEF ASKED FOR, AND THE REASON IS A
MEASUREMENT.** It asked for "the pose stream's last 60 s peak deg/s". There is
no such stream: `state.body_pose` is a STATE row overwritten on every frame
(`telemetry.py:352-365`), and the `body.pose` LEDGER row is written only on the
MOVING EDGE (`telemetry.py:367-385`: `if moving == self._moving: return`). A
difference between two edge rows is an average over an arbitrary interval and
would UNDERSTATE a fast move -- a rate of the edges, not of the head. What is
published is `/health.body.motion_detail.head_speed`, the body's own budget
counters, which are **head.yaw only** (`budget.py:207`, "only head.yaw has
one") -- and head.yaw is exactly the joint the explore slew governs. So the
clause is read as the body states it: the cap at or above the slew, and nothing
clamped while we watched.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
import urllib.error
import urllib.request

#: `gaze_policy.SLEW_DEG_PER_S`, which this script may not import. Carried as a
#: PARAMETER with the source named, so a reader can check it against the module
#: and a change there does not make this silently wrong -- it makes the default
#: stale and visible, which is what `--slew-deg-per-s` is for.
EXPLORE_SLEW_DEG_PER_S = 17.5

#: `~/.local/share/hexapod/hexapod.db` is the STORE; `~/.local/state/hexapod/`
#: is the LOG directory. A query against the wrong one finds no file and returns
#: a zero that reads as a clean answer (CLAUDE.md, 2026-10-13, twice).
DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"

MISSING = object()


def _at(node, path: str):
    """The value at a dotted path, or `MISSING` -- never None for both cases.

    The whole point: `None` is a legitimate published value on these surfaces
    (`/health.body.mood_push`'s null is the knob's honest OFF state), so a
    reader that returns None for an absent key has collapsed two causes into
    one blank. Callers print `MISSING` as "not published".
    """
    cur = node
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return MISSING
        cur = cur[part]
    return cur


def _get_health(url: str, timeout: float) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def _print_keys(label: str, node, *, prefix: str = "") -> None:
    """Every key with its TYPE, which is the whitelist rule's own form.

    A loop that prints scalars only reported `/health.body.mood_push` ABSENT
    while it was a published null, so this prints every key at every level with
    `type()` beside it and never filters by value.
    """
    if not isinstance(node, dict):
        print(f"  {prefix or label}: {type(node).__name__} = {node!r}")
        return
    for key in sorted(node):
        value = node[key]
        where = f"{prefix}{key}" if prefix else key
        if isinstance(value, dict):
            print(f"  {where}: dict({len(value)})")
            _print_keys(label, value, prefix=f"{where}.")
        else:
            shown = repr(value)
            if len(shown) > 120:
                shown = shown[:117] + "..."
            print(f"  {where}: {type(value).__name__} = {shown}")


def _store_reads(path: str) -> dict:
    """`state.mute` and the newest `social.gaze_policy` row's `who`.

    Read-only, one connection, `mode=ro` and **NOT `immutable=1`**.

    **`immutable=1` MADE THIS BLIND AND THE TEST CAUGHT IT: "no such table:
    state".** The flag tells SQLite the file cannot change, so it skips the WAL
    -- and this store runs in WAL mode, which means everything the brain has
    written since the last checkpoint is invisible. Against the LIVE store that
    is not an error, it is a convincing empty answer: `state.mute` reads NO ROW
    and the clause fails for a reason that has nothing to do with the robot. I
    chose the flag to avoid taking a lock; `mode=ro` already does that, and it
    reads the WAL. A reader is shown a window it must find rows in before its
    zero is believed (CLAUDE.md), and this one was shown a fresh database.

    Both reads NAME their absence rather than defaulting: a missing
    `state.mute` row is not an unmuted robot.
    """
    out: dict = {}
    uri = f"file:{path}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    except sqlite3.Error as exc:
        return {"store_error": f"{type(exc).__name__}: {exc}"}
    try:
        cur = conn.execute(
            "SELECT json, updated_at FROM state WHERE key = 'mute'")
        row = cur.fetchone()
        if row is None:
            out["mute"] = "NO ROW (not the same as unmuted)"
            out["mute_updated_at"] = None
        else:
            #: A STATE row's `updated_at` is the last WRITE, not the last
            #: CHANGE, so it is printed beside the value and never read as
            #: "muted since": an unchanged value under a moving stamp is a
            #: toggle (CLAUDE.md, the 2026-09-28 `state.mute` reading).
            out["mute"] = row[0]
            out["mute_updated_at"] = row[1]
        #: The newest policy row, by the ledger's own id order.
        cur = conn.execute(
            "SELECT json FROM ledger WHERE json_extract(json, '$.event') = ? "
            "ORDER BY id DESC LIMIT 1", ("social.gaze_policy",))
        row = cur.fetchone()
        if row is None:
            out["gaze_policy_row"] = "NONE EVER WRITTEN"
        else:
            payload = json.loads(row[0])
            #: Selected BY KEY NAME. The row carries a person key and this
            #: output is read by a human in a terminal; `who` is a roster key
            #: (`id:Ryan`), never a transcript, and nothing else is taken.
            out["gaze_policy_row"] = {
                k: payload.get(k) for k in ("event", "ts", "kind", "who", "why")
                if k in payload}
    except sqlite3.Error as exc:
        out["store_error"] = f"{type(exc).__name__}: {exc}"
    finally:
        conn.close()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    #: NO CODE DEFAULT for the service address: an address in a code default is
    #: a silent fallback to a dead host, and the fabric's `192.168.200.2` sat in
    #: one for days after the fabric was removed (147 Part B.2).
    parser.add_argument("--health-url", required=True,
                        help="the brain's /health, e.g. http://127.0.0.1:8080/health")
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--interval-s", type=float, default=3.0,
                        help="between the two samples; 'climbing' needs both")
    parser.add_argument("--slew-deg-per-s", type=float,
                        default=EXPLORE_SLEW_DEG_PER_S,
                        help="gaze_policy.SLEW_DEG_PER_S; checked, not imported")
    parser.add_argument("--timeout-s", type=float, default=10.0)
    args = parser.parse_args(argv)

    store = args.store
    if store.startswith("~"):
        import os.path

        store = os.path.expanduser(store)

    print(f"REARM READ start {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"  health-url {args.health_url}")
    print(f"  store {store}")
    print(f"  interval {args.interval_s}s   slew {args.slew_deg_per_s} deg/s")

    try:
        first = _get_health(args.health_url, args.timeout_s)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"CLAUSE 0 FAILED: /health did not answer: "
              f"{type(exc).__name__}: {exc}")
        return 2
    time.sleep(max(0.0, args.interval_s))
    try:
        second = _get_health(args.health_url, args.timeout_s)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"CLAUSE 0 FAILED: /health answered once and then not: "
              f"{type(exc).__name__}: {exc}")
        return 2

    print("\n--- /health.social (every key, with its type) ---")
    _print_keys("social", _at(second, "social"))
    print("\n--- /health.body.gaze_relay ---")
    _print_keys("gaze_relay", _at(second, "body.gaze_relay"))
    print("\n--- /health.body.motion_detail.head_speed ---")
    _print_keys("head_speed", _at(second, "body.motion_detail.head_speed"))
    print("\n--- the store ---")
    reads = _store_reads(store)
    _print_keys("store", reads)

    failures: list[str] = []

    #: ---- CLAUSE 1: the layer is on and reachable --------------------------
    enabled = _at(second, "social.enabled")
    if enabled is MISSING:
        failures.append("clause 1: /health.social has no `enabled` key")
    elif enabled is not True:
        failures.append(
            f"clause 1: the social layer is not enabled ({enabled!r}; with "
            f"BRAIN_SOCIAL_MOMENT off the block carries a `reason`): "
            f"{_at(second, 'social.reason')!r}")

    #: ---- CLAUSE 2: frames are REACHING the body ---------------------------
    #: The pair, from the two owners. `passed` is the POLICY's decision and
    #: lives on the driver's cumulative counts; the relay keeps its own
    #: `dropped` for the SOCKET's queue drops and mirrors the policy's refusal
    #: as `policy_dropped`. A read that took the relay's `dropped` for the
    #: policy's would report 0 straight through the 2026-10-05 fault, in which
    #: a named Follow dropped 8,429 frames while /health said `policy: follow`.
    before = _at(first, "body.gaze_relay.policy.counts.passed")
    after = _at(second, "body.gaze_relay.policy.counts.passed")
    pol_dropped = _at(second, "body.gaze_relay.policy.counts.dropped")
    relay_pol_dropped = _at(second, "body.gaze_relay.counters.policy_dropped")
    print(f"\npassed {before!r} -> {after!r} over {args.interval_s}s; "
          f"policy dropped {pol_dropped!r} (relay mirror "
          f"{relay_pol_dropped!r})")
    if MISSING in (before, after):
        failures.append(
            "clause 2: body.gaze_relay.policy.counts.passed is NOT PUBLISHED "
            "(not the same as zero) -- the relay may be off")
    elif not isinstance(before, int) or not isinstance(after, int):
        failures.append(f"clause 2: passed is not an integer: {before!r}, {after!r}")
    elif after <= before:
        failures.append(
            f"clause 2: `passed` is NOT CLIMBING ({before} -> {after} over "
            f"{args.interval_s}s). With a named Follow this is the 2026-10-05 "
            f"shape: the policy is refusing the frames it is named for")
    if isinstance(pol_dropped, int) and pol_dropped:
        failures.append(
            f"clause 2: the policy has dropped {pol_dropped} frame(s); with "
            f"`passed` climbing too this is a policy named for somebody who is "
            f"not in front of the camera, which is not a fault by itself -- "
            f"read `who` below before acting")

    #: ---- CLAUSE 3: the head is not being asked to outrun the slew ---------
    cap = _at(second, "body.motion_detail.head_speed.cap_deg_per_s")
    clamped_before = _at(first, "body.motion_detail.head_speed.clamped_moves")
    clamped_after = _at(second, "body.motion_detail.head_speed.clamped_moves")
    refused_peak = _at(second, "body.motion_detail.head_speed.peak_refused_deg_per_s")
    print(f"head.yaw cap {cap!r} deg/s; clamped_moves {clamped_before!r} -> "
          f"{clamped_after!r}; peak_refused {refused_peak!r} deg/s")
    if cap is MISSING:
        failures.append(
            "clause 3: head_speed is NOT PUBLISHED. The body publishes these "
            "from 0.8.8; a missing block means an older body or no telemetry "
            "yet, and the clause cannot be read -- it is not a pass")
    else:
        if isinstance(cap, (int, float)) and cap < args.slew_deg_per_s:
            failures.append(
                f"clause 3: the body's head.yaw cap ({cap} deg/s) is BELOW the "
                f"explore slew ({args.slew_deg_per_s} deg/s), so every explore "
                f"goal will be clamped")
        if (isinstance(clamped_before, int) and isinstance(clamped_after, int)
                and clamped_after > clamped_before):
            failures.append(
                f"clause 3: the head was clamped while we watched "
                f"({clamped_before} -> {clamped_after} moves, peak refused "
                f"{refused_peak} deg/s): something is commanding faster than "
                f"the cap. NOTE these counters are head.yaw ONLY "
                f"(budget.py:207) and say nothing about the antennas or the "
                f"body yaw")

    #: ---- CLAUSE 4: who the head is on, against the roster -----------------
    who = _at(second, "body.gaze_relay.policy.policy.who")
    kind = _at(second, "body.gaze_relay.policy.policy.kind")
    moment_who = _at(second, "social.moment.policy_who")
    print(f"policy {kind!r} who {who!r}; social.moment.policy_who "
          f"{moment_who!r}; newest row {reads.get('gaze_policy_row')!r}")
    if kind is MISSING:
        failures.append("clause 4: the relay publishes no policy kind")
    elif kind == "follow" and who is None:
        print("  NOTE Follow(None) passes every frame: this is the knob OFF "
              "behaviour and the one that tracks a face.")
    elif kind == "explore":
        failures.append(
            "clause 4: the policy is EXPLORE, so the head is doing its own "
            "thing. With BRAIN_GAZE_POLICY=1 that is the boot state and it "
            "clears when the social layer names somebody; if it has not "
            "cleared with him in the room, the roster is not naming him")

    #: ---- CLAUSE 5: the microphone ----------------------------------------
    #: Printed, never a failure: a muted robot is a legitimate state and the
    #: re-arm may be taken on one. It is here because a reader of this output
    #: who does not know will read every zero above as the robot being broken.
    print(f"state.mute {reads.get('mute')!r} "
          f"(updated_at {reads.get('mute_updated_at')!r}; the last WRITE, "
          f"never 'muted since')")
    if "store_error" in reads:
        failures.append(f"clause 5: the store could not be read: "
                        f"{reads['store_error']}")

    print()
    if failures:
        print(f"REARM READ: NOT CLEAR, {len(failures)} clause(s) failed")
        for line in failures:
            print(f"  FAILED {line}")
        return 1
    print("REARM READ: CLEAR -- the layer is on, `passed` is climbing with no "
          "policy drops, the head.yaw cap is at or above the explore slew and "
          "nothing was clamped while we watched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
