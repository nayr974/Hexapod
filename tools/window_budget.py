#!/usr/bin/env python3
"""THE FULL WINDOW'S ARITHMETIC, IN ONE PLACE: ceiling, guard, unit ceiling.

Brief 421. On 2026-11-09 414's FULL receipt on gx10-1 stopped the engine at
21:31:32Z under a guard of 90 minutes and an `arm_watcher` ceiling of 6407 s --
two TYPED numbers, sized from receipts under 5125 s -- while the gates had grown
to about 107 minutes (test 15, orders 46, clock 45). The guard was BELOW the
ceiling, so its `docker start` fired at 23:01:33Z under the running gates; Tier A
was down 99 minutes, in his evening, and Ryan spoke to the robot twice and was
not answered (docs/rules/incidents.md, 2026-11-09 23:23Z).

What changed, and what this file is the single writer of:

  * ONLY THE GATES THAT NEED THE ENGINE DOWN RUN IN THE WINDOW -- the replay
    arms (`make test-replay`). `test`, `test-orders` and `test-clock` run first,
    with the engine LIVE (`tools/window_receipt.sh ... --phase engine-free`).
  * THE CEILING IS DERIVED: the in-window gates' last measured seconds (the
    worst of the newest three FULL receipts that measured them) x 1.25.
  * THE GUARD IS DERIVED: exactly ceiling + the engine's measured load (the
    worst of the newest three `TierA 200 after ~Ns` lines in the window logs) +
    10 minutes. There is NO floor: the old 90-minute default is gone (planning,
    2026-11-10), because a floor of 90 minutes under a ~12-minute window is 90
    minutes of outage if the script dies. A typed guard below the derived one is
    refused; a typed guard above it is the guard.
  * THE UNIT CEILING (`arm_watcher.sh --ceiling window`, the unit's
    `RuntimeMaxSec`) is the same derivation: ceiling + load + 5 minutes, so the
    order is ALWAYS ceiling < unit < guard and the restore can never fire under
    a measurement that is still alive. It is NOT the bare ceiling, and that is a
    reading of the brief stated out loud: the unit also holds the script's own
    `docker start` and serve wait (~558 s, results 237 s9) AFTER the gates, so a
    RuntimeMaxSec of `ceiling` alone would kill every window in its serve wait.
  * NO HOURS RULE: a window opens whenever it is run (decision 157, Ryan:
    "This is a hobby project where I expect no uptime when we're doing
    development."). Only its length is bounded, by the guard above.

NO PRIOR MEASUREMENT IS NEVER ZERO. With nothing measured the figure is a
printed FALLBACK, larger than anything measured, and says so on its own line.

THE CODE TREE (brief 425), the one function both phases of a FULL receipt
key on. The window phase refused (exit 99) unless the engine-free phase was
green for the same FULL tree, and `arm_watcher.sh` wants origin/main an
ancestor of HEAD -- so a docs-only commit on origin between the phases forced
a rebase, the tree id changed, and 105 minutes of engine-free gates ran again
for a change to no code. `code_tree()` is the tree with the top-level `docs/`
and `bench/` entries left out, hashed as git hashes a tree (`git hash-object
-t tree`, WITHOUT `-w`: nothing is written to the object store of the tree
under receipt). `tools/four_gates.sh` writes it as the receipt's `CODE-TREE`
line beside `TREE`; `tools/window_receipt.sh` matches the window on it. Only
those two top-level names are excluded: `brain/docs/`, a file named `docs.md`
or anything under `tools/` still changes the hash.

USAGE
    tools/window_budget.py [--archive DIR] [--typed-guard-min N]
        prints the derivation, one `key value` line per figure, and exits
        0 derived, 3 a typed guard below the derived one (refused).
    tools/window_budget.py --code-tree DIR [--rev REV]
        prints `code_tree <id>` for REV (default HEAD) in DIR and exits 0;
        exits 1 with the reason on stderr when git cannot answer.

Stdlib only, read-only: it opens receipts and logs and writes nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import re
import subprocess
import sys
from pathlib import Path

#: The margin over the worst measured in-window run (246 step 8's 25%).
MARGIN = 1.25
#: After the gates and the load, before the guard: the brief's "+ 10 min".
GUARD_SLACK_S = 600
#: After the gates and the load, before the unit is killed: half the guard's.
UNIT_SLACK_S = 300
#: How many of the newest measurements the worst is taken over.
NEWEST = 3
#: NO MEASUREMENT IS NEVER ZERO. 600 s is about four times gx10-1's measured two
#: replay invocations (73.90 s and 88.74 s, results 275), labelled FALLBACK.
FALLBACK_GATES_S = 600
#: 558 s after `docker start` to a serving engine, measured on gx10-1 on this
#: script's first production run (2026-10-19, results 237 s9), labelled FALLBACK.
FALLBACK_LOAD_S = 558

GATE_RE = re.compile(r"^GATE (\S+) exit (\d+)\s+(\S+) -> (\S+)")
SUMMARY_RE = re.compile(r" in ([0-9]+(?:\.[0-9]+)?)s\b")
LOAD_RE = re.compile(r"TierA 200 after ~([0-9]+)s")
#: The two markers the Makefile prints before a replay invocation, in `make
#: test` and after `make test-orders`. Read from the gate logs of a receipt taken
#: before 421, where the replay arms ran inside the whole-suite gates.
REPLAY_MARKERS = ("--- the replay gate, alone",)


#: The top-level entries the code tree leaves out (425). The same two prefixes
#: `tools/union_check.py`'s `DOCS_PREFIXES` treats as docs-only.
CODE_TREE_EXCLUDED = (b"docs", b"bench")


class CodeTreeUnread(RuntimeError):
    """git could not answer: never a hash, never defaulted."""


def code_tree(repo: Path, rev: str = "HEAD") -> str:
    """The id of REV's tree with the top-level `docs/` and `bench/` trees removed.

    Built from `git ls-tree -z` (the stored order, which removing entries keeps
    valid) into the raw tree object and hashed by `git hash-object -t tree
    --stdin` with NO `-w`, so the id is exactly what `git mktree` would write
    and nothing is written. A blob or link that happens to be named `docs` or
    `bench` is code, not docs, and stays in."""
    def git(*args: str, data: bytes | None = None) -> bytes:
        got = subprocess.run(["git", "-C", str(repo), *args], input=data,
                             capture_output=True)
        if got.returncode != 0:
            raise CodeTreeUnread(f"git {' '.join(args)} in {repo} exited {got.returncode}: "
                                 + got.stderr.decode(errors="replace").strip())
        return got.stdout
    body = b""
    for entry in git("ls-tree", "-z", f"{rev}^{{tree}}").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.split(b" ")
        if kind == b"tree" and name in CODE_TREE_EXCLUDED:
            continue
        #: ls-tree pads a tree's mode to `040000`; the object itself says `40000`.
        body += mode.lstrip(b"0") + b" " + name + b"\0" + bytes.fromhex(oid.decode())
    out = git("hash-object", "-t", "tree", "--stdin", data=body).decode().strip()
    if not out:
        raise CodeTreeUnread(f"git hash-object gave nothing in {repo}")
    return out


def _stamp(s: str) -> dt.datetime | None:
    try:
        return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.UTC)
    except ValueError:
        return None


def _header(text: str, key: str) -> str | None:
    for line in text.splitlines():
        if line.startswith(key):
            return line[len(key):].strip()
    return None


def replay_seconds_in_log(log: Path) -> float | None:
    """The replay invocation's own pytest wall time in a pre-421 gate log: the
    last `in N s` summary AFTER the replay marker. None when there is none."""
    try:
        lines = log.read_text(errors="replace").splitlines()
    except OSError:
        return None
    at = [i for i, ln in enumerate(lines) if ln.startswith(REPLAY_MARKERS)]
    if not at:
        return None
    found = None
    for ln in lines[at[-1]:]:
        m = SUMMARY_RE.search(ln)
        if m:
            found = float(m.group(1))
    return found


def in_window_seconds(receipt: Path) -> tuple[float, str] | None:
    """How long the gates that need the engine down took in one FULL receipt,
    and how that was read; None when the receipt cannot say.

    A 421 window receipt (`phase: window`) is its own GATE lines summed. A
    receipt from before 421 (no `phase:` line) ran the replay arms inside
    `test` and `test-orders`, so their two replay invocations are read out of
    those gate logs. An engine-free receipt is not an in-window measurement.
    """
    try:
        text = receipt.read_text(errors="replace")
    except OSError:
        return None
    if _header(text, "mode:") is None or not _header(text, "mode:").startswith("FULL"):
        return None
    phase = _header(text, "phase:")
    if phase is not None:
        if not phase.startswith("window"):
            return None
        total = 0.0
        n = 0
        for line in text.splitlines():
            m = GATE_RE.match(line)
            if not m:
                continue
            a, b = _stamp(m.group(3)), _stamp(m.group(4))
            if a is None or b is None or b < a:
                return None
            total += (b - a).total_seconds()
            n += 1
        return (total, f"{n} window GATE line(s)") if n else None
    parts = []
    for name in ("test.log", "test-orders.log"):
        s = replay_seconds_in_log(receipt.parent / name)
        if s is None:
            return None
        parts.append(s)
    return (sum(parts), "pre-421: the replay invocations in test.log + test-orders.log "
            f"({parts[0]:.2f}s + {parts[1]:.2f}s)")


def _receipts(archive: Path) -> list[Path]:
    return sorted({*archive.glob("*/gates/receipt.txt"), *archive.glob("*/*/gates/receipt.txt")})


def measured_gates(archive: Path) -> list[tuple[str, float, Path, str]]:
    """(RECEIPT start, seconds, path, how) for every FULL receipt that measured
    its in-window gates, newest first by its own start stamp."""
    rows = []
    for r in _receipts(archive):
        got = in_window_seconds(r)
        if got is None:
            continue
        start = _header(r.read_text(errors="replace"), "RECEIPT start") or ""
        rows.append((start, got[0], r, got[1]))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def measured_loads(archive: Path) -> list[tuple[float, int, Path]]:
    """(mtime, seconds, path) for every window log that recorded a load, newest
    first. The LAST such line of a log is its window's own restart."""
    rows = []
    for log in archive.glob("*/*.log"):
        try:
            hits = LOAD_RE.findall(log.read_text(errors="replace"))
            mtime = log.stat().st_mtime
        except OSError:
            continue
        if hits:
            rows.append((mtime, int(hits[-1]), log))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def derive(archive: Path) -> dict:
    gates = measured_gates(archive)[:NEWEST]
    if gates:
        gates_s = max(g[1] for g in gates)
        gates_src = "MEASURED, worst of the newest {} FULL receipt(s): {}".format(
            len(gates), "; ".join(f"{g[2]} {g[1]:.0f}s ({g[3]})" for g in gates))
    else:
        gates_s = float(FALLBACK_GATES_S)
        gates_src = (f"FALLBACK {FALLBACK_GATES_S}s -- no FULL receipt under {archive} "
                     "measured its in-window gates; NOT ZERO, larger than any measured")
    loads = measured_loads(archive)[:NEWEST]
    if loads:
        load_s = max(row[1] for row in loads)
        load_src = "MEASURED, worst of the newest {} window log(s): {}".format(
            len(loads), "; ".join(f"{row[2]} {row[1]}s" for row in loads))
    else:
        load_s = FALLBACK_LOAD_S
        load_src = (f"FALLBACK {FALLBACK_LOAD_S}s (results 237 s9, gx10-1 2026-10-19) -- no "
                    f"'TierA 200 after ~Ns' line in any {archive}/*/*.log")
    ceiling_s = math.ceil(gates_s * MARGIN)
    guard_min_s = ceiling_s + load_s + GUARD_SLACK_S
    guard_s = guard_min_s
    unit_s = ceiling_s + load_s + UNIT_SLACK_S
    assert ceiling_s < unit_s < guard_min_s <= guard_s, (ceiling_s, unit_s, guard_s)
    return {
        "gates_s": math.ceil(gates_s), "gates_src": gates_src,
        "load_s": load_s, "load_src": load_src,
        "ceiling_s": ceiling_s, "unit_s": unit_s,
        "guard_min_s": guard_min_s, "guard_s": guard_s,
        "guard_min": math.ceil(guard_s / 60),
        "expected_s": math.ceil(gates_s) + load_s,
    }


def apply_typed_guard(d: dict, typed_min: int | None) -> tuple[bool, str]:
    """A typed guard is accepted only at or above `ceiling + load + 10 min`.
    Above it, it is the guard; below it, refused. Omitted, the derived guard
    is the guard, exactly -- no floor."""
    if typed_min is None:
        return True, (f"guard DERIVED {d['guard_s']}s = ceiling {d['ceiling_s']}s + load "
                      f"{d['load_s']}s + {GUARD_SLACK_S}s (no floor)")
    if typed_min * 60 < d["guard_min_s"]:
        return False, (f"REFUSED: the typed guard {typed_min} min ({typed_min * 60}s) is BELOW "
                       f"the derived minimum {d['guard_min_s']}s = ceiling {d['ceiling_s']}s + "
                       f"load {d['load_s']}s + {GUARD_SLACK_S}s; a guard under that can fire "
                       "under the gates it protects (414, 2026-11-09)")
    d["guard_s"] = typed_min * 60
    d["guard_min"] = typed_min
    return True, (f"guard TYPED {typed_min} min ({typed_min * 60}s), at or above the derived "
                  f"minimum {d['guard_min_s']}s, so accepted")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="window_budget.py", description=__doc__.split("\n")[0])
    ap.add_argument("--archive", type=Path, default=Path.home() / "bench-archive")
    ap.add_argument("--typed-guard-min", type=int, default=None)
    ap.add_argument("--code-tree", type=Path, default=None, metavar="DIR")
    ap.add_argument("--rev", default="HEAD")
    a = ap.parse_args(argv)
    if a.code_tree is not None:
        try:
            print(f"code_tree {code_tree(a.code_tree, a.rev)}")
        except CodeTreeUnread as e:
            print(f"code_tree UNREAD: {e}", file=sys.stderr)
            return 1
        return 0
    d = derive(a.archive)
    ok, guard_line = apply_typed_guard(d, a.typed_guard_min)
    for key in ("gates_s", "load_s", "ceiling_s", "unit_s", "guard_s", "guard_min", "expected_s"):
        print(f"{key} {d[key]}")
    print(f"gates_src {d['gates_src']}")
    print(f"load_src {d['load_src']}")
    print(f"rule ceiling = ceil(gates x {MARGIN}); unit = ceiling + load + {UNIT_SLACK_S}s; "
          f"guard = ceiling + load + {GUARD_SLACK_S}s (a typed guard may only be higher)")
    print(f"guard_line {guard_line}")
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main())
