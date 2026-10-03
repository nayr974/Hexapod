"""Task 138 Part B: what one interpretation call costs on this box's Tier B.

**AMBIENT HTTP CALLS TO THE ALREADY-RUNNING ENGINE AND NOTHING ELSE.** Nothing is
started, stopped, reloaded or recreated, and the reason is a dependency this box
carries: `tts-qwen3-vc.service` **Requires** `tier-b-qwen36-a3b.service` and
`tier-b-qwen36-a3b-watchdog.service` is **BoundBy** it, so stopping Tier B would take
the robot's voice down with it. The census is printed before the first call.

**THE BODY IS PRODUCTION'S, BUILT BY PRODUCTION'S OWN CODE.** `l4.interpret_request`
makes the `JsonRequest` and the gateway's own `_body` renders it, so the bench cannot
drift from what the robot would send -- CLAUDE.md's n = 1 lesson, where a dry run
that omitted `chat_template_kwargs.enable_thinking` burned 200 tokens into an empty
content field and scored the arm unparseable.

**THE READING RULE WAS COMMITTED BEFORE THIS FILE EXISTED** (results 138 § 2b, commit
321256f3): the `kind` is consumed by anything only if the duplicate arm agrees with
itself on at least 17 of 20 pairs; below that it is telemetry. This script reports
against that and computes no threshold of its own.

**THE KEY IS READ BY A NON-EXECUTING PARSER** and never printed, never passed on a
command line. The 2026-09-20 rotation -- a sourced env file ran an unquoted hex value
as a command and printed it into a transcript -- is why.

Usage:  .venv/bin/python bench/138/bench_interpret.py [out.json]
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
for part in ("brain", "mind", "perception"):
    sys.path.insert(0, str(REPO / part / "src"))

from brain.social import l4  # noqa: E402
from brain.social import rows as social_rows  # noqa: E402
from brain.social.scene import SceneFeed, SceneTask  # noqa: E402
from brain.store import Store  # noqa: E402

ENGINE = "http://192.168.200.2:8004"
ENV_FILE = pathlib.Path.home() / ".config/hexapod/speech-box.env"
#: The three the keep rule reads. A row is kept only when EACH moved by exactly 1,
#: so a request that shared its window with another is DROPPED as contaminated
#: rather than averaged in (task 53 F2: one row in twelve was hit and announced
#: itself three ways).
COUNTERS = ("vllm:request_queue_time_seconds_count",
            "vllm:request_prefill_time_seconds_count",
            "vllm:request_inference_time_seconds_count")
#: The box's OWN 1 Hz record, already running as `hexapod-1hz.service` -- referenced
#: rather than duplicated, because two samplers of one quantity is two things to
#: reconcile.
ONE_HZ = pathlib.Path.home() / ".local/state/hexapod/1hz"

N_DISTINCT = 40
N_PAIRS = 20
SPEECH_UNITS = ("tier-b-qwen36-a3b.service", "tier-b-qwen36-a3b-watchdog.service",
                "tts-qwen3-vc.service", "stt-nemo-speech.service",
                "stt-second-pass.service")


def api_key() -> str:
    """`VLLM_API_KEY`, by a parser that does not execute. Never printed."""
    for line in ENV_FILE.read_text().splitlines():
        if line.strip().startswith("VLLM_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("VLLM_API_KEY is not in the env file")


def census() -> list[str]:
    """The speech units and what a stop of each would pull down. Printed FIRST."""
    out = []
    for unit in SPEECH_UNITS:
        got = subprocess.run(
            ["systemctl", "--user", "show", "-p",
             "ActiveState,RequiredBy,BoundBy,ConsistsOf,Requires", unit],
            capture_output=True, text=True).stdout
        fields = {k: v for k, v in
                  (ln.split("=", 1) for ln in got.splitlines() if "=" in ln) if v}
        out.append(f"{unit}: " + "; ".join(f"{k}={v}" for k, v in sorted(fields.items())))
    return out


def get(path: str, key: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(ENGINE + path, headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode()


def counters(key: str) -> dict[str, float]:
    """The three counters, now. Exact name matching -- a PREFIX match also takes the
    `_created` series (the process start time, emitted second, last assignment wins),
    which is how a delta read 0.0 on every row of a whole bench (task 50 Part H)."""
    body = get("/metrics", key, timeout=5.0)
    found: dict[str, float] = {}
    for line in body.splitlines():
        if not line or line.startswith("#"):
            continue
        name, _, value = line.partition(" ")
        bare = name.split("{")[0]
        if bare in COUNTERS:
            found[bare] = found.get(bare, 0.0) + float(value)
    return found


def scenes(n: int) -> list[dict]:
    """`n` DISTINCT scenes, each built by calling 131's own writer.

    `SceneTask.compute()` over a seeded `room_now`, never a hand-written scene dict:
    the row under test is the row the robot really publishes, and a shape this file
    invented could not be the thing being measured.
    """
    from brain.row_keys import (
        ROOM_ROSTER,
        ROOM_STATE_KEY,
        ROSTER_ATTENTIVE,
        ROSTER_BEARING_DEG,
        ROSTER_IDENTITY,
        ROSTER_KEY,
        ROSTER_PRESENT_S,
    )

    out: list[dict] = []
    activities = list(social_rows.ACTIVITIES) if hasattr(social_rows, "ACTIVITIES") else [
        "reading", "working", "eating", "talking", "resting", "unknown"]
    with tempfile.TemporaryDirectory() as tmp:
        store = Store.open(pathlib.Path(tmp) / "bench.db")
        wall = [1_791_000_000.0]
        mono = [1000.0]
        task = SceneTask(store, SceneFeed(), clock=lambda: mono[0],
                         wall=lambda: wall[0])
        for index in range(n):
            people = index % 3
            roster = [{
                ROSTER_KEY: f"id:P{person}" if person == 0 else f"anon:{index:02x}{person}",
                ROSTER_IDENTITY: "named" if person == 0 else "anon",
                ROSTER_ATTENTIVE: bool((index + person) % 2),
                ROSTER_BEARING_DEG: float((index * 7 + person * 30) % 90 - 45),
                ROSTER_PRESENT_S: float(10 + index * 13 + person),
            } for person in range(people)]
            store.set("state", ROOM_STATE_KEY, {"json": {
                ROOM_ROSTER: roster, "people": people,
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S.000Z",
                                    time.gmtime(wall[0])),
            }}, writer="perception")
            mono[0] += 60.0
            wall[0] += 60.0
            scene = task.compute()
            if scene is None:
                continue
            scene = dict(scene)
            #: The activity is the gist's field and perception's fold is not running
            #: in this bench, so it is set here from a fixed rotation -- declared,
            #: because it is the one value not derived from the writer.
            scene[social_rows.SCENE_ACTIVITY] = activities[index % len(activities)]
            out.append(scene)
    return out


def interleave(distinct: list[dict], pairs: int) -> list[tuple[int, dict, int | None]]:
    """The call order: `pairs` of the distinct scenes repeated NONADJACENTLY.

    A duplicate next to its original would measure the engine's own cache as much as
    the model's agreement, so each repeat is placed `pairs` slots later -- far enough
    that other requests sit between, close enough that the engine has not restarted.
    """
    plan: list[tuple[int, dict, int | None]] = [
        (i, scene, None) for i, scene in enumerate(distinct)]
    for n in range(pairs):
        origin = n * (len(distinct) // pairs)
        at = min(len(plan), origin + pairs + 1 + n)
        plan.insert(at, (origin, distinct[origin], origin))
    return plan


def main(argv: list[str]) -> int:
    key = api_key()
    print(f"START {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print("the speech units, before the first call:")
    for line in census():
        print("  " + line)
    print(f"the 1 Hz record (this box's own, already running): {ONE_HZ}")

    built = scenes(N_DISTINCT)
    print(f"{len(built)} distinct scenes, built by calling SceneTask.compute()")
    plan = interleave(built, N_PAIRS)
    print(f"{len(plan)} calls planned ({N_PAIRS} of them repeats, nonadjacent)")

    before_all = get("/metrics", key)
    rows_out: list[dict] = []
    for position, (index, scene, repeat_of) in enumerate(plan):
        brief, _keys = l4.scene_brief(scene, None, now=1_791_000_000.0)
        request = l4.interpret_request(brief)
        from brain.gateway.gateway import _body

        class _Cfg:
            served_model_name = "tier-b"

        body = _body(_Cfg(), request, stream=False)
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": request.schema_name,
                            "schema": dict(request.schema), "strict": True},
        }
        pre = counters(key)
        started = time.monotonic()
        error = ""
        data: dict = {}
        try:
            req = urllib.request.Request(
                ENGINE + "/v1/chat/completions",
                data=json.dumps(body).encode(),
                headers={"Authorization": f"Bearer {key}",
                         "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                data = json.loads(resp.read().decode())
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
        call_ms = int((time.monotonic() - started) * 1000)
        post = counters(key)
        deltas = {name: round(post.get(name, 0.0) - pre.get(name, 0.0), 3)
                  for name in COUNTERS}
        clean = all(abs(deltas[name] - 1.0) < 1e-9 for name in COUNTERS)

        content = ""
        completion = None
        if data:
            choice = (data.get("choices") or [{}])[0]
            content = (choice.get("message") or {}).get("content") or ""
            completion = (data.get("usage") or {}).get("completion_tokens")
        kind, note = l4.parse_interpretation(_loads(content))
        rows_out.append({
            "position": position, "scene": index, "repeat_of": repeat_of,
            "call_ms": call_ms, "completion_tokens": completion,
            "kind": kind, "note_chars": len(note), "clean": clean,
            "deltas": deltas, "error": error,
            "parsed": kind is not None,
        })
        print(f"  {position:>3} scene {index:>2}"
              f"{' (repeat of ' + str(repeat_of) + ')' if repeat_of is not None else ''}"
              f"  {call_ms:>6} ms  kind={kind}  clean={clean}"
              f"{'  ' + error if error else ''}", flush=True)
    after_all = get("/metrics", key)

    kept = [r for r in rows_out if r["clean"] and r["error"] == ""]
    parsed = [r for r in kept if r["parsed"]]
    ms = sorted(r["call_ms"] for r in kept)
    firsts = {r["scene"]: r["kind"] for r in rows_out if r["repeat_of"] is None}
    agree = [(r["scene"], firsts.get(r["scene"]), r["kind"])
             for r in rows_out if r["repeat_of"] is not None]
    agreed = sum(1 for _s, a, b in agree if a is not None and a == b)

    summary = {
        "calls": len(rows_out), "kept": len(kept),
        "dropped_contaminated": sum(1 for r in rows_out if not r["clean"]),
        "errors": sum(1 for r in rows_out if r["error"]),
        "parse_failures": len(kept) - len(parsed),
        "call_ms": {
            "p50": _pct(ms, 50), "p90": _pct(ms, 90), "max": ms[-1] if ms else None,
        },
        "completion_tokens": {
            "p50": _pct(sorted(r["completion_tokens"] for r in kept
                               if r["completion_tokens"] is not None), 50),
            "max": max((r["completion_tokens"] for r in kept
                        if r["completion_tokens"] is not None), default=None),
        },
        "kinds": _tally(r["kind"] for r in kept),
        "duplicate_pairs": len(agree), "duplicate_agreed": agreed,
        "rule_17_of_20": {
            "threshold": 17, "observed": agreed,
            "verdict": "CONSUMED" if agreed >= 17 else "TELEMETRY",
        },
    }
    print("\n" + json.dumps(summary, indent=1))
    path = pathlib.Path(argv[0]) if argv else None
    if path is not None:
        path.write_text(json.dumps({
            "summary": summary, "rows": rows_out,
            "metrics_before": before_all, "metrics_after": after_all,
            "units": census(),
        }, indent=1))
        print(f"wrote {path}")
    print(f"END {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    return 0


def _loads(text: str):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def _pct(values: list, pct: int):
    if not values:
        return None
    return values[min(len(values) - 1, int(len(values) * pct / 100))]


def _tally(items) -> dict:
    out: dict = {}
    for one in items:
        out[str(one)] = out.get(str(one), 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
