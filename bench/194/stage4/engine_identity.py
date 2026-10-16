"""R2: the container under test is NAMED, proven RUNNING, and proven to be the
one answering on the port.

The fault R2 repairs is a BLIND INSTRUMENT, which is worse than a broken one
----------------------------------------------------------------------------
`bench/60/gx10-1/run.py:18` hardcodes `docker inspect qwen38-flash` and
`run.py:23` greps that container's logs. On stage 4's candidate arm
`qwen38-flash` is STOPPED and the stand-in answers 18300, so every call
degrades into a WRONG ANSWER rather than an error:

  * `identity()` returns the stopped container with `Running: False`;
  * `serve()` finds the OLD startup line in the stopped container's log and
    returns the LIVE engine's serve stamp as the candidate's;
  * `gate(since)` then counts production errors since that wrong stamp;
  * `/v1/models` 200s anyway, because the STAND-IN is listening;
  * `run.py:118`'s boot-identity guard compares the stopped container to
    itself, so it is stable and NEVER FIRES.

The arm runs to completion and writes an `identity.json` naming the wrong
engine. `blind_identity()` below reproduces that exactly, as the control.

The repair, and why it is unreachable rather than forbidden
-----------------------------------------------------------
`make_identity(name)` is the only way to get an identity out of this module
and it has no default for `name`: `run_arm.py` makes `--container` a REQUIRED
argument, so absence is an argparse error and never a fallback. Three
assertions, each ABSENT-not-zero:

 1. `State.Running is True`. A stopped container is ABSENT, not a reading.
 2. `/metrics` on the port under test reports `process_start_time_seconds`.
    Missing -> raise. Never 0.
 3. That process-start time matches the start time of `State.Pid` **or of one
    of its descendants**, read from `/proc/<pid>/stat` field 22 against
    `/proc/stat btime`. This is the one that actually matters: it binds the
    container NAMED to the process ANSWERING.

Why "or a descendant", measured rather than assumed: `qwen38-flash` runs
`vllm` as its own entrypoint (`.Path = vllm`) so its `State.Pid` IS the API
server and matches to 0.000 s. `qwen38-standin-194c` runs
`/opt/nvidia/nvidia_entrypoint.sh` (`.Path`, measured 2026-10-16) with `vllm`
as `.Config.Cmd[0]`, so its `State.Pid` is a shell wrapper and the API server
is a CHILD. A root-pid-only check would have aborted the candidate arm on a
healthy engine. The matching pid is printed, so the reader sees which one it
was and whether it was the root.

A pid inside the named container's subtree is unambiguously that container's.
A different container's engine is not in that subtree, so a wrong `--container`
cannot satisfy this.
"""

from __future__ import annotations

# bench/194/stage4/ is committed; a stray interpreter run must not
# leave __pycache__ in the tree beside it.
import sys as _sys

_sys.dont_write_bytecode = True

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx

#: Exactly `run.py:19`'s keys, so the dict this module returns is
#: substitutable for task 60's and `run.py:118`'s per-row comparison still
#: means what it meant.
TASK60_KEYS = ("Id", "Image", "Path", "Args", "RestartCount")

#: One clock tick is 1/100 s here (`os.sysconf('SC_CLK_TCK')` = 100), so the
#: coarsest the /proc side can be is 0.01 s. 0.05 s is five ticks.
DEFAULT_TOLERANCE_S = 0.05


class EngineIdentityError(RuntimeError):
    pass


def docker_inspect(name: str) -> dict:
    """`docker inspect` only -- read-only, and the only docker verb here."""
    try:
        out = subprocess.check_output(
            ["docker", "inspect", name], text=True, timeout=15, stderr=subprocess.PIPE
        )
    except subprocess.CalledProcessError as exc:
        raise EngineIdentityError(
            f"docker inspect {name!r} failed (rc={exc.returncode}): "
            f"{(exc.stderr or '').strip()[:300]} -- an absent container is "
            f"ABSENT, not a container with Running=False"
        ) from exc
    raw = json.loads(out)
    if len(raw) != 1:
        raise EngineIdentityError(
            f"docker inspect {name!r} returned {len(raw)} objects, expected 1"
        )
    return raw[0]


def blind_identity(name: str) -> dict:
    """Task 60's `run.py:18-19` logic VERBATIM, parameterised only in the name.

    This is the control for R2's reverse-apply, not a code path any arm uses.
    It is here so the blind reading can be printed beside the repaired one,
    on the same container, in the same run.
    """
    raw = json.loads(
        subprocess.check_output(["docker", "inspect", name], text=True, timeout=15)
    )[0]
    return {k: raw[k] for k in TASK60_KEYS} | {
        "StartedAt": raw["State"]["StartedAt"],
        "Running": raw["State"]["Running"],
    }


def identity_of(name: str) -> dict:
    """Task 60's identity shape, for the NAMED container, asserting Running."""
    raw = docker_inspect(name)
    state = raw["State"]
    if state.get("Running") is not True:
        raise EngineIdentityError(
            f"container {name!r} is not running: State.Running="
            f"{state.get('Running')!r} Status={state.get('Status')!r} "
            f"ExitCode={state.get('ExitCode')!r} "
            f"OOMKilled={state.get('OOMKilled')!r} "
            f"FinishedAt={state.get('FinishedAt')!r}. A stopped container is "
            f"ABSENT, not a reading -- this is the exact degradation R2 "
            f"repairs (bench/60/gx10-1/run.py:18)."
        )
    return {k: raw[k] for k in TASK60_KEYS} | {
        "StartedAt": state["StartedAt"],
        "Running": state["Running"],
    }


# ---------------------------------------------------------------- /proc side


def _clk_tck() -> int:
    return os.sysconf("SC_CLK_TCK")


def _btime() -> int:
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith("btime "):
            return int(line.split()[1])
    raise EngineIdentityError("/proc/stat has no btime line: ABSENT, not 0")


def proc_start_epoch(pid: int, btime: int | None = None) -> float:
    """Epoch seconds at which `pid` started. `/proc/<pid>/stat` field 22."""
    stat = Path(f"/proc/{pid}/stat").read_text()
    # comm may contain spaces and parens; split after the LAST ')'.
    after_comm = stat[stat.rindex(")") + 2 :].split()
    starttime_ticks = int(after_comm[19])  # field 22 == index 19 after field 3
    return (btime if btime is not None else _btime()) + starttime_ticks / _clk_tck()


def _ppid(pid: int) -> int:
    stat = Path(f"/proc/{pid}/stat").read_text()
    return int(stat[stat.rindex(")") + 2 :].split()[1])  # field 4


def pid_subtree(root: int) -> list[int]:
    """`root` plus every descendant, from /proc. World-readable; no sudo."""
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            children.setdefault(_ppid(pid), []).append(pid)
        except (FileNotFoundError, ProcessLookupError, PermissionError, ValueError):
            continue  # the process exited mid-scan; recorded by its absence
    out, stack = [], [root]
    while stack:
        pid = stack.pop()
        out.append(pid)
        stack.extend(children.get(pid, ()))
    return out


# -------------------------------------------------------------- engine side


def metrics_process_start(base_url: str, timeout: float = 10.0) -> float:
    """`process_start_time_seconds` off the engine ANSWERING on `base_url`."""
    url = base_url.rstrip("/") + "/metrics"
    response = httpx.get(url, timeout=timeout, trust_env=False)
    response.raise_for_status()
    values = []
    for line in response.text.splitlines():
        if not line or line.startswith("#"):
            continue
        head, _, value = line.rpartition(" ")
        if head.split("{")[0] == "process_start_time_seconds":
            values.append(float(value))
    if not values:
        raise EngineIdentityError(
            f"{url} exposes no process_start_time_seconds. That is ABSENT, "
            f"not 0: without it the container cannot be bound to the "
            f"answering process and the arm must not run."
        )
    if len(values) != 1:
        raise EngineIdentityError(
            f"{url} exposes {len(values)} process_start_time_seconds values "
            f"{values}: ambiguous, so not a reading."
        )
    return values[0]


def served_model_ids(base_url: str, timeout: float = 10.0) -> list[str]:
    response = httpx.get(
        base_url.rstrip("/") + "/v1/models", timeout=timeout, trust_env=False
    )
    response.raise_for_status()
    return [d["id"] for d in response.json().get("data", [])]


def assert_serving(
    name: str,
    base_url: str = "http://127.0.0.1:18300",
    tolerance_s: float = DEFAULT_TOLERANCE_S,
    expect_model: str | None = "qwen3.8-flash-next",
) -> dict:
    """Prove the container NAMED is the engine ANSWERING on `base_url`.

    Returns the evidence. Raises on anything short of proof.
    """
    raw = docker_inspect(name)
    state = raw["State"]
    if state.get("Running") is not True:
        raise EngineIdentityError(
            f"container {name!r} is not running (Status={state.get('Status')!r}, "
            f"ExitCode={state.get('ExitCode')!r}); it cannot be the engine "
            f"answering {base_url}"
        )
    pid = int(state.get("Pid") or 0)
    if pid <= 0:
        raise EngineIdentityError(
            f"container {name!r} reports State.Pid={state.get('Pid')!r}: ABSENT, not 0"
        )

    served = metrics_process_start(base_url)
    btime = _btime()
    subtree = pid_subtree(pid)
    starts: dict[int, float] = {}
    for candidate in subtree:
        try:
            starts[candidate] = proc_start_epoch(candidate, btime)
        except (FileNotFoundError, ProcessLookupError, PermissionError, ValueError):
            continue
    matches = {p: s for p, s in starts.items() if abs(s - served) <= tolerance_s}

    evidence = {
        "container": name,
        "container_id": raw["Id"],
        "container_path": raw.get("Path"),
        "container_started_at": state["StartedAt"],
        "container_main_pid": pid,
        "base_url": base_url,
        "metrics_process_start_time_seconds": served,
        "clk_tck": _clk_tck(),
        "btime": btime,
        "tolerance_s": tolerance_s,
        "subtree_pids": sorted(subtree),
        "subtree_start_epochs": {str(p): round(s, 3) for p, s in sorted(starts.items())},
        "matching_pids": sorted(matches),
        "matched_root_pid": pid in matches,
        "delta_s_best": (
            round(min(abs(s - served) for s in starts.values()), 4) if starts else None
        ),
    }

    if not matches:
        raise EngineIdentityError(
            "THE NAMED CONTAINER IS NOT THE ENGINE ANSWERING.\n"
            f"  container       {name} (id {raw['Id'][:16]}, pid {pid}, "
            f"started {state['StartedAt']})\n"
            f"  {base_url}/metrics process_start_time_seconds = {served}\n"
            f"  no pid in that container's subtree ({len(subtree)} pids) "
            f"started within {tolerance_s}s of it; closest delta "
            f"{evidence['delta_s_best']}s\n"
            "  -> either another container holds the port, or the engine is "
            "not a descendant of State.Pid. Do NOT run the arm: this is the "
            "wrong-answer-rather-than-an-error case R2 exists to make "
            "unreachable."
        )

    if expect_model is not None:
        ids = served_model_ids(base_url)
        evidence["served_model_ids"] = ids
        if expect_model not in ids:
            raise EngineIdentityError(
                f"{base_url}/v1/models does not offer {expect_model!r}; it "
                f"offers {ids!r}. The brain 404s on any other id "
                f"(bench/194/stage3/standin_create_c.sh:509-512)."
            )

    return evidence


def make_identity(name: str, base_url: str | None = None, tolerance_s: float = DEFAULT_TOLERANCE_S):
    """The replacement for `run.identity`.

    `run.py` calls `identity()` with no arguments once per row (`run.py:118`),
    so the container name is closed over, and the per-row call is the cheap
    half -- one `docker inspect`, no HTTP. The serving binding is the
    expensive half and is asserted once by `run_arm.py` before the arm and
    once after it, which is where a mid-arm port steal would show.
    """
    if not name or not isinstance(name, str):
        raise EngineIdentityError("make_identity requires a container NAME; there is no default")

    def identity() -> dict:
        return identity_of(name)

    identity.container = name  # type: ignore[attr-defined]
    identity.base_url = base_url  # type: ignore[attr-defined]
    identity.tolerance_s = tolerance_s  # type: ignore[attr-defined]
    return identity


def main() -> int:
    parser = argparse.ArgumentParser(
        description="R2's reverse-apply: drive the repaired identity path "
        "against a container and print what it does. The blind form "
        "(task 60's) is printed beside it on the same container."
    )
    parser.add_argument("--container", required=True, help="REQUIRED. No default.")
    parser.add_argument("--base", default="http://127.0.0.1:18300")
    parser.add_argument("--tolerance-s", type=float, default=DEFAULT_TOLERANCE_S)
    parser.add_argument("--expect-model", default="qwen3.8-flash-next")
    parser.add_argument(
        "--skip-serving",
        action="store_true",
        help="assert Running only; do not touch the port (for a container "
        "that is deliberately not the one serving)",
    )
    args = parser.parse_args()

    print(f"### MARKER identity_probe container={args.container} base={args.base}")

    print("--- CONTROL: task 60's identity() logic, same container (run.py:18-19) ---")
    try:
        blind = blind_identity(args.container)
        print(
            "  task60 identity() RETURNED A READING at exit 0: "
            + json.dumps(
                {
                    "Id": blind["Id"][:16],
                    "Running": blind["Running"],
                    "StartedAt": blind["StartedAt"],
                }
            )
        )
        if blind["Running"] is not True:
            print(
                "  ^^ THIS IS THE BLIND FORM: a stopped container answered as "
                "a measurement, with Running=False, and raised nothing."
            )
    except Exception as exc:
        print(f"  task60 identity() raised {type(exc).__name__}: {str(exc)[:200]}")

    print("--- REPAIRED: engine_identity.identity_of() ---")
    rc = 0
    try:
        ident = identity_of(args.container)
        print("  PASS Running=True; identity keys " + json.dumps(sorted(ident)))
        print("  Id=" + ident["Id"][:16] + " StartedAt=" + ident["StartedAt"])
    except EngineIdentityError as exc:
        print(f"  ERRORED (as required): {exc}")
        return 2

    if args.skip_serving:
        print("--- SERVING BINDING: skipped by --skip-serving ---")
        return rc

    print("--- REPAIRED: engine_identity.assert_serving() ---")
    try:
        evidence = assert_serving(
            args.container, args.base, args.tolerance_s, args.expect_model or None
        )
        print("  PASS bound. evidence:")
        print(json.dumps(evidence, indent=2))
    except EngineIdentityError as exc:
        print(f"  ERRORED (as required): {exc}")
        return 3
    except Exception as exc:
        print(f"  ERRORED {type(exc).__name__}: {str(exc)[:400]}")
        return 4
    return rc


if __name__ == "__main__":
    sys.exit(main())
