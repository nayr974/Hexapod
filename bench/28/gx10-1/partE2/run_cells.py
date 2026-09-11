#!/usr/bin/env python3
"""Task 28 E.2: run the three cells under a live-conversation gate.

`speak_trace28.py` marks and excludes overlapping runs but does not gate, retry
or abort. Ryan is awake and talking to his robot, so this wrapper adds the three
things planning asked for and nothing else:

  GATE   a run starts only when no run on `reachy` is speaking and none has an
         unwritten `speech_outcome`.
  ABORT  if a voice user row lands on `reachy` mid-run, the child is killed BY
         PID and the run is discarded.
  RETRY  keep going until --want clean runs per cell, or the budget expires.

E.2 speaks on session `bench19-speak` over its own socket, NOT through the Pi,
so this gate is about engine contention with Ryan's live turns, not about
speaking into his room.
"""
from __future__ import annotations
import argparse, datetime, json, os, pathlib, signal, sqlite3, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
DB = 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
TRACE = HERE / "speak_trace28.py"


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def q(sql, args=()):
    c = sqlite3.connect(DB, uri=True)
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


def max_turn() -> int:
    r = q("select coalesce(max(id),0) from turns where session_id='reachy'")
    return r[0][0]


def gate_ok(quiet_s: float) -> tuple[bool, str]:
    """No unfinished assistant turn, and nothing on reachy for quiet_s."""
    rows = q("select id,ts,role,speech_outcome from turns where session_id='reachy' order by id desc limit 1")
    if not rows:
        return True, "no rows"
    _id, ts, role, outcome = rows[0]
    t = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    age = (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds()
    if role == "assistant" and outcome is None:
        return False, f"assistant turn {_id} has no speech_outcome yet"
    if role == "user":
        return False, f"user turn {_id} awaiting a reply ({age:.0f}s old)"
    if age < quiet_s:
        return False, f"last turn {_id} only {age:.0f}s ago (<{quiet_s:.0f}s)"
    return True, f"quiet {age:.0f}s since turn {_id}"


def new_voice_rows(base: int):
    return q("select id,ts,role,source,substr(coalesce(text,''),1,60) from turns "
             "where session_id='reachy' and id>? and role='user' order by id", (base,))


def run_cell(cell: str, probes: int, want: int, deadline: float, quiet_s: float, gap: float):
    out = HERE / "runs"
    clean, discarded, attempt = [], [], 0
    while len(clean) < want and time.time() < deadline:
        attempt += 1
        ok, why = gate_ok(quiet_s)
        while not ok and time.time() < deadline:
            print(f"[{now()}] {cell} probes={probes}: GATE HELD — {why}", flush=True)
            time.sleep(5)
            ok, why = gate_ok(quiet_s)
        if time.time() >= deadline:
            break
        base = max_turn()
        print(f"[{now()}] {cell} probes={probes}: attempt {attempt} starting ({why}); baseline turn {base}", flush=True)
        cmd = [os.environ.get("HOME", "") + "/.local/bin/uv", "run", "python", str(TRACE),
               "--cell", cell, "--busy-count", str(probes), "--runs", "1",
               "--out", str(out), "--no-pi", "--start-run", str(attempt)]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        aborted = None
        while p.poll() is None:
            if time.time() > deadline + 120:
                p.send_signal(signal.SIGTERM); aborted = "budget"; break
            hits = new_voice_rows(base)
            if hits:
                print(f"[{now()}] {cell} probes={probes}: VOICE ROW MID-RUN — killing pid {p.pid}", flush=True)
                for h in hits:
                    print(f"    {h}", flush=True)
                p.send_signal(signal.SIGTERM)
                try: p.wait(timeout=20)
                except subprocess.TimeoutExpired: p.kill()
                aborted = f"voice row {hits[0][0]}"
                break
            time.sleep(1)
        outp = p.stdout.read() if p.stdout else ""
        rc = p.returncode
        if aborted:
            discarded.append({"attempt": attempt, "reason": f"aborted: {aborted}", "rc": rc})
            print(f"[{now()}] {cell} probes={probes}: attempt {attempt} DISCARDED ({aborted})", flush=True)
        elif rc != 0:
            discarded.append({"attempt": attempt, "reason": f"exit {rc}", "rc": rc})
            print(f"[{now()}] {cell} probes={probes}: attempt {attempt} DISCARDED (exit {rc})", flush=True)
            print("   ", outp.strip().splitlines()[-4:] if outp.strip() else "(no output)", flush=True)
        else:
            hits = new_voice_rows(base)
            if hits:
                discarded.append({"attempt": attempt, "reason": f"voice row after: {hits[0][0]}"})
                print(f"[{now()}] {cell} probes={probes}: attempt {attempt} DISCARDED (voice row landed during it)", flush=True)
            else:
                clean.append({"attempt": attempt})
                print(f"[{now()}] {cell} probes={probes}: attempt {attempt} CLEAN ({len(clean)}/{want})", flush=True)
        time.sleep(gap)
    return clean, discarded, attempt


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--want", type=int, default=3)
    ap.add_argument("--budget-min", type=float, default=20.0)
    ap.add_argument("--quiet-s", type=float, default=20.0)
    ap.add_argument("--gap", type=float, default=8.0)
    a = ap.parse_args()
    deadline = time.time() + a.budget_min * 60
    print(f"[{now()}] E.2 gated run: want {a.want} clean per cell, budget {a.budget_min:.0f} min, "
          f"quiet gate {a.quiet_s:.0f}s", flush=True)
    print(f"[{now()}] E.2 speaks on session bench19-speak over its own socket — NOT through the Pi", flush=True)
    summary = {}
    for cell, probes in (("remote-idle", 0), ("remote-busy", 1), ("remote-busy", 2)):
        key = f"{cell}-probes{probes}"
        print(f"\n[{now()}] ===== CELL {key} =====", flush=True)
        clean, disc, att = run_cell(cell, probes, a.want, deadline, a.quiet_s, a.gap)
        summary[key] = {"clean": len(clean), "discarded": len(disc), "attempts": att, "discards": disc}
        print(f"[{now()}] {key}: {len(clean)} clean, {len(disc)} discarded, {att} attempts", flush=True)
        if time.time() >= deadline:
            print(f"[{now()}] BUDGET EXPIRED — remaining cells not run", flush=True)
            break
    (HERE / "e2-gated-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\n[{now()}] SUMMARY {json.dumps(summary)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
