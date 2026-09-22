#!/usr/bin/env python3
"""Task 62: scoped transport comparison for the production Tier-A counter.

Offline checks use httpx.MockTransport. ``measure`` is for GX1's bounded live
Task 61 window; it is never run on GX2. The production module is not edited.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import os
import resource
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

import httpx

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "brain/src"))
from brain.context import tokenizer as production  # noqa: E402

FIXTURE = REPO / "bench/60/gx10-1/fixture.json"
HERE = Path(__file__).resolve().parent
POST_CEILING = 250
TIME_CEILING_S = 300
REPEATS = 3


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class Lifecycle:
    def __init__(self) -> None:
        self.constructed = 0
        self.actual_clients = 0
        self.entered = 0
        self.exited = 0
        self.closed = 0
        self.posts = 0
        self.bodies: list[dict[str, Any]] = []


class Lease:
    """A context-manager lease that deliberately does not own the shared client."""
    def __init__(self, client: httpx.Client, life: Lifecycle,
                 before_post: Callable[[dict[str, Any]], Any] | None = None,
                 after_post: Callable[[dict[str, Any]], Any] | None = None) -> None:
        self.client, self.life = client, life
        self.before_post, self.after_post = before_post, after_post

    def __enter__(self) -> "Lease":
        self.life.entered += 1
        return self

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        body = copy.deepcopy(kwargs.get("json"))
        ticket = self.before_post(body) if self.before_post else None
        self.life.posts += 1
        self.life.bodies.append(body)
        started = time.monotonic()
        response, error = None, None
        try:
            response = self.client.post(url, **kwargs)
            return response
        except BaseException as exc:
            error = f"{type(exc).__name__}: {str(exc)[:160]}"
            raise
        finally:
            if self.after_post:
                self.after_post({"ticket": ticket, "body_sha256": digest(body),
                                 "elapsed_ms": (time.monotonic() - started) * 1000,
                                 "status": getattr(response, "status_code", None),
                                 "error": error})

    def __exit__(self, *_: Any) -> None:
        self.life.exited += 1


class OwnedLease(Lease):
    """A fresh lease owns and closes exactly one client."""
    def __exit__(self, *_: Any) -> None:
        super().__exit__()
        self.client.close()
        self.life.closed += 1


class HttpxProxy:
    """Replace only tokenizer.py's module binding; never edit shared httpx."""
    def __init__(self, original: Any, factory: Callable[..., Any]) -> None:
        self._original, self.Client = original, factory

    def __getattr__(self, name: str) -> Any:
        return getattr(self._original, name)


@contextlib.contextmanager
def client_scope(kind: str, life: Lifecycle, *, transport: httpx.BaseTransport | None = None,
                 before_post: Callable[[dict[str, Any]], Any] | None = None,
                 after_post: Callable[[dict[str, Any]], Any] | None = None):
    """Temporarily inject fresh clients or leases over one reusable client."""
    original_module = production.httpx
    original_client = httpx.Client
    shared: httpx.Client | None = None

    def make_client(**kwargs: Any):
        nonlocal shared
        life.constructed += 1
        if transport is not None:
            kwargs["transport"] = transport
        if kind == "fresh":
            life.actual_clients += 1
            return OwnedLease(original_client(**kwargs), life, before_post, after_post)
        if shared is None:
            life.actual_clients += 1
            shared = original_client(**kwargs)
        return Lease(shared, life, before_post, after_post)

    proxy = HttpxProxy(original_module, make_client)
    production.httpx = proxy  # type: ignore[assignment]
    try:
        assert httpx.Client is original_client
        assert production.httpx is proxy
        yield
    finally:
        production.httpx = original_module
        if shared is not None:
            shared.close()
            life.closed += 1
        if production.httpx is not original_module or httpx.Client is not original_client:
            raise AssertionError("httpx binding was not restored")


def tools_spec() -> list[dict[str, Any]]:
    return [json.loads(FIXTURE.read_text())["tool"]]


def texts() -> dict[str, str]:
    fixture = json.loads(FIXTURE.read_text())
    return {
        "ordinary": fixture["bootstrap"] + "\n\n" + fixture["history"],
        "long": fixture["bootstrap"] + "\n\n" + fixture["long_history"],
        "unicode_boundary": "Café 👩🏽‍🔬—CEDAR-01; x xx e\u0301 é\n" + fixture["history"],
    }


def mock_handler(*, omit_plain: bool = False):
    """Model production fallback semantics; counts are deterministic, not a tokenizer."""
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "prompt" in body:
            if omit_plain:
                return httpx.Response(404, json={"error": "plain disabled"})
            return httpx.Response(200, json={"count": len(body["prompt"].encode()) // 5 + 7})
        messages = body.get("messages") or []
        if len(messages) == 1:
            return httpx.Response(400, json={"error": "No user query found in messages."})
        expected = {"model", "messages", "add_generation_prompt", "add_special_tokens",
                    "chat_template_kwargs"}
        if body.get("tools"):
            expected.add("tools")
        if set(body) != expected or body["add_generation_prompt"] is not False or body["add_special_tokens"] is not False:
            return httpx.Response(422, json={"error": "shape"})
        thinking = body["chat_template_kwargs"].get("enable_thinking")
        if type(thinking) is not bool:
            return httpx.Response(422, json={"error": "thinking shape"})
        base = len(messages[0]["content"].encode()) // 5 + 7
        wrapper = 10 + (38 if thinking else 0)
        tool_cost = len(canonical(body.get("tools", [])).encode()) // 7
        count = base + wrapper + tool_cost
        return httpx.Response(200, json={"count": count})
    return handler


def run_case(kind: str, text: str, *, thinking: bool, tools: bool,
             handler: Callable[[httpx.Request], httpx.Response] | None = None,
             base: str = "http://127.0.0.1:18300", api_key: str | None = None,
             before_post: Callable[[dict[str, Any]], Any] | None = None,
             after_post: Callable[[dict[str, Any]], Any] | None = None) -> dict[str, Any]:
    life = Lifecycle()
    transport = httpx.MockTransport(handler) if handler else None
    start_cpu = resource.getrusage(resource.RUSAGE_SELF)
    start = time.perf_counter_ns()
    with client_scope(kind, life, transport=transport,
                      before_post=before_post, after_post=after_post):
        counter = production.tier_a_counter(base, "qwen3.8-flash-next", api_key=api_key,
                                            enable_thinking=thinking,
                                            tools=tools_spec() if tools else None,
                                            timeout=60)
        counts, call_wall_ms, call_cpu_ms = [], [], []
        for _ in range(REPEATS):
            before_cpu = resource.getrusage(resource.RUSAGE_SELF)
            before = time.perf_counter_ns()
            counts.append(counter(text))
            after = time.perf_counter_ns()
            after_cpu = resource.getrusage(resource.RUSAGE_SELF)
            call_wall_ms.append((after - before) / 1e6)
            call_cpu_ms.append(((after_cpu.ru_utime + after_cpu.ru_stime) -
                                (before_cpu.ru_utime + before_cpu.ru_stime)) * 1000)
    end = time.perf_counter_ns()
    end_cpu = resource.getrusage(resource.RUSAGE_SELF)
    return {
        "transport": kind, "thinking": thinking, "tools": tools,
        "counts": counts, "call_wall_ms": call_wall_ms, "call_cpu_ms": call_cpu_ms,
        "initialization_call_index": 0, "steady_call_indices": [1, 2],
        "posts": life.posts, "bodies": life.bodies,
        "body_sha256": [digest(x) for x in life.bodies],
        "factory_calls": life.constructed, "actual_clients": life.actual_clients,
        "entered": life.entered,
        "exited": life.exited, "closed": life.closed,
        "wall_ms": (end - start) / 1e6,
        "cpu_ms": ((end_cpu.ru_utime + end_cpu.ru_stime) -
                   (start_cpu.ru_utime + start_cpu.ru_stime)) * 1000,
    }


def validate_pair(fresh: dict[str, Any], reuse: dict[str, Any]) -> None:
    assert fresh["counts"] == reuse["counts"]
    assert fresh["bodies"] == reuse["bodies"]
    assert fresh["posts"] == reuse["posts"] == 6  # reject + 2 calibration + 3 counts
    assert fresh["factory_calls"] == fresh["actual_clients"] == fresh["closed"] == fresh["posts"]
    assert reuse["factory_calls"] == reuse["posts"]
    assert reuse["actual_clients"] == reuse["closed"] == 1
    assert fresh["entered"] == fresh["exited"] == fresh["posts"]
    assert reuse["entered"] == reuse["exited"] == reuse["posts"]


def schedule() -> list[dict[str, Any]]:
    rows = [{"text": name, "thinking": thinking, "tools": tools}
            for name in texts() for thinking in (False, True) for tools in (False, True)]
    for index, row in enumerate(rows):
        row.update(case_index=index,
                   order=["fresh", "reuse"] if index % 2 == 0 else ["reuse", "fresh"])
    return rows


def evidence(row: dict[str, Any]) -> dict[str, Any]:
    """Keep bodies for validation in memory; publish only bounded receipts."""
    return {key: value for key, value in row.items() if key != "bodies"}


class BudgetRefused(RuntimeError):
    pass


class LiveRecorder:
    """Durable POST admission and bounded evidence for GX1's live run."""
    def __init__(self, out: Path, *, post_ceiling: int = POST_CEILING,
                 time_ceiling_s: float = TIME_CEILING_S) -> None:
        self.out, self.post_ceiling = out, post_ceiling
        self.deadline = time.monotonic() + time_ceiling_s
        self.admitted = 0
        self.attempted = 0
        self.receipts = out / "post-receipts.jsonl"

    def _append(self, row: dict[str, Any]) -> None:
        with self.receipts.open("a") as fh:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def before(self, body: dict[str, Any]) -> dict[str, Any]:
        ticket = {"attempt_index": self.attempted, "post_index": self.admitted,
                  "body_sha256": digest(body)}
        self.attempted += 1
        reason = None
        if self.admitted >= self.post_ceiling:
            reason = "post ceiling reached"
        elif time.monotonic() >= self.deadline:
            reason = "time ceiling reached"
        if reason:
            self._append({**ticket, "event": "refused", "admitted": False,
                          "refusal": reason})
            raise BudgetRefused(reason)
        self.admitted += 1
        self._append({**ticket, "event": "started", "admitted": True})
        return ticket

    def after(self, result: dict[str, Any]) -> None:
        ticket = result.pop("ticket") or {}
        self._append({**ticket, "event": "completed", "admitted": True, **result})

    def checkpoint(self, rows: list[dict[str, Any]]) -> None:
        target = self.out / "partial-rows.json"
        temporary = self.out / "partial-rows.json.tmp"
        temporary.write_text(json.dumps(rows, indent=2) + "\n")
        os.replace(temporary, target)

    def failure(self, exc: BaseException, rows: list[dict[str, Any]]) -> None:
        self.checkpoint(rows)
        (self.out / "failure.json").write_text(json.dumps({
            "status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:300]}",
            "admitted_posts": self.admitted, "completed_arm_rows": len(rows),
        }, indent=2) + "\n")


def manifest() -> dict[str, Any]:
    rows = schedule()
    return {
        "mode": "dry-run", "network": False,
        "fixture": str(FIXTURE.relative_to(REPO)),
        "fixture_sha256": hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
        "production_source": "brain/src/brain/context/tokenizer.py",
        "production_source_sha256": hashlib.sha256((REPO / "brain/src/brain/context/tokenizer.py").read_bytes()).hexdigest(),
        "payload_shapes_and_balanced_order": rows,
        "repeats_per_counter": REPEATS,
        "posts_per_arm_if_fallback": 6,
        "planned_posts": len(rows) * 2 * 6,
        "post_ceiling": POST_CEILING, "time_ceiling_s": TIME_CEILING_S,
        "httpx_phase_timeout_s": 60,
        "required_outer_actor_wall_timeout_s": 60,
        "phases": ["client initialization plus first fallback/calibration count",
                   "two steady counts on the same counter"],
        "outputs": ["rows.json", "offline-checks.json", "dry-run.json"],
        "note": "Live measure is GX1-only; Task61 actor must enforce each request's 60s wall deadline because httpx timeout is phase-based. Timing cannot establish turn-path savings.",
    }


def offline(out: Path) -> dict[str, Any]:
    begun = time.monotonic()
    rows = []
    for spec in schedule():
        text = texts()[spec["text"]]
        pair = {}
        for kind in spec["order"]:
            pair[kind] = run_case(kind, text, thinking=spec["thinking"],
                                  tools=spec["tools"], handler=mock_handler())
        validate_pair(pair["fresh"], pair["reuse"])
        rows.append({"spec": spec, "fresh": pair["fresh"], "reuse": pair["reuse"]})
    controls = {}
    for name, mutation in {
        "wrong_count": lambda a, b: b["counts"].__setitem__(0, b["counts"][0] + 1),
        "wrong_tool_shape": lambda a, b: b["bodies"][3].pop("tools", None),
        "wrong_thinking_shape": lambda a, b: b["bodies"][3]["chat_template_kwargs"].update(enable_thinking="wrong"),
        "omitted_calibration": lambda a, b: b["bodies"].__delitem__(2),
    }.items():
        a, b = copy.deepcopy(rows[-1]["fresh"]), copy.deepcopy(rows[-1]["reuse"])
        mutation(a, b)
        try:
            validate_pair(a, b)
        except (AssertionError, IndexError, KeyError):
            controls[name] = "rejected"
        else:
            raise AssertionError("negative control accepted: " + name)
    # Actual plain-calibration failure semantics: overhead remains zero, both arms equal.
    fallback = []
    for kind in ("fresh", "reuse"):
        fallback.append(run_case(kind, texts()["unicode_boundary"], thinking=True, tools=True,
                                 handler=mock_handler(omit_plain=True)))
    assert fallback[0]["counts"] == fallback[1]["counts"]
    assert fallback[0]["posts"] == fallback[1]["posts"] == 6
    controls["plain_calibration_unavailable_visible_equal"] = "passed"
    # The adapter must not intercept unrelated users of the shared httpx module.
    original_binding, original_client = production.httpx, httpx.Client
    life = Lifecycle()
    unrelated_transport = httpx.MockTransport(lambda request: httpx.Response(204))
    try:
        with client_scope("reuse", life, transport=unrelated_transport):
            assert httpx.Client is original_client
            with httpx.Client(transport=unrelated_transport) as unrelated:
                assert unrelated.get("http://unrelated.invalid/control").status_code == 204
            with production.httpx.Client(timeout=1):
                pass
            raise RuntimeError("injected cleanup control")
    except RuntimeError as exc:
        assert str(exc) == "injected cleanup control"
    assert production.httpx is original_binding and httpx.Client is original_client
    assert life.closed == 1
    controls["unrelated_httpx_unaffected_and_exception_restored"] = "passed"
    # Admission happens inside Lease.post. A refusal must retain earlier receipts
    # and the last completed arm checkpoint before propagating.
    scratch_root = Path("/dev/shm/model-performance-d9d10")
    scratch_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="task62-budget-", dir=scratch_root) as name:
        control_out = Path(name)
        recorder = LiveRecorder(control_out, post_ceiling=2, time_ceiling_s=30)
        retained = [{"case_index": -1, "transport": "control-complete"}]
        recorder.checkpoint(retained)
        try:
            run_case("reuse", texts()["ordinary"], thinking=False, tools=False,
                     handler=mock_handler(), before_post=recorder.before,
                     after_post=recorder.after)
        except BudgetRefused as exc:
            recorder.failure(exc, retained)
        else:
            raise AssertionError("pre-POST budget control was not refused")
        receipts = [json.loads(line) for line in recorder.receipts.read_text().splitlines()]
        # Production calibration deliberately catches its plain-probe failure,
        # so the next count POST reaches the same admission refusal and reraises.
        admitted_tickets = {x["attempt_index"] for x in receipts if x["admitted"]}
        assert len(receipts) == 6 and len(admitted_tickets) == 2
        assert sum(x["event"] == "started" for x in receipts) == 2
        assert sum(x["event"] == "completed" for x in receipts) == 2
        assert sum(x["event"] == "refused" for x in receipts) == 2
        assert receipts[-1]["admitted"] is False
        assert json.loads((control_out / "partial-rows.json").read_text()) == retained
        assert json.loads((control_out / "failure.json").read_text())["admitted_posts"] == 2
    controls["pre_post_refusal_retains_receipts_partial_rows_and_failure"] = "passed"
    actual_mock_posts = (sum(x[a]["posts"] for x in rows for a in ("fresh", "reuse")) +
                         sum(x["posts"] for x in fallback) + len(admitted_tickets))
    refused_attempts = sum(x["event"] == "refused" for x in receipts)
    offline_attempts = actual_mock_posts + refused_attempts
    assert offline_attempts <= POST_CEILING
    assert time.monotonic() - begun < TIME_CEILING_S
    out.mkdir(parents=True, exist_ok=True)
    (out / "rows.json").write_text(json.dumps([
        {"spec": row["spec"], "fresh": evidence(row["fresh"]),
         "reuse": evidence(row["reuse"])} for row in rows
    ], indent=2, ensure_ascii=False) + "\n")
    result = {"status": "passed", "pairs": len(rows), "controls": controls,
              "actual_mock_posts": actual_mock_posts,
              "refused_pre_post_attempts": refused_attempts,
              "offline_attempts": offline_attempts,
              "count_query": "actual=sum(rows fresh/reuse posts)+sum(fallback posts)+unique admitted control tickets; refused=count(control event=refused); attempts=actual+refused",
              "elapsed_s": time.monotonic() - begun,
              "fallback": [evidence(row) for row in fallback]}
    (out / "offline-checks.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def live_measure(args: argparse.Namespace) -> dict[str, Any]:
    key = os.environ.get(args.api_key_env) if args.api_key_env else None
    start = time.monotonic()
    args.out.mkdir(parents=True, exist_ok=False)
    recorder = LiveRecorder(args.out)
    completed_arms: list[dict[str, Any]] = []
    paired_rows = []
    try:
        for spec in schedule():
            pair: dict[str, dict[str, Any]] = {}
            for kind in spec["order"]:
                row = run_case(kind, texts()[spec["text"]], thinking=spec["thinking"],
                               tools=spec["tools"], base=args.base, api_key=key,
                               before_post=recorder.before, after_post=recorder.after)
                pair[kind] = row
                completed_arms.append({"spec": spec, "transport": kind,
                                       "row": evidence(row)})
                recorder.checkpoint(completed_arms)
            validate_pair(pair["fresh"], pair["reuse"])
            paired_rows.append({"spec": spec, "fresh": evidence(pair["fresh"]),
                                "reuse": evidence(pair["reuse"])})
    except BaseException as exc:
        recorder.failure(exc, completed_arms)
        raise
    (args.out / "rows.json").write_text(json.dumps(paired_rows, indent=2) + "\n")
    result = {"status": "passed", "posts": recorder.admitted,
              "elapsed_s": time.monotonic() - start, "pairs": len(paired_rows)}
    (args.out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    modes = ap.add_mutually_exclusive_group(required=True)
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--offline-check", action="store_true")
    modes.add_argument("--measure", action="store_true")
    ap.add_argument("--base", default="http://127.0.0.1:18300")
    ap.add_argument("--api-key-env")
    ap.add_argument("--out", type=Path, default=HERE)
    args = ap.parse_args()
    if args.dry_run:
        plan = manifest()
        assert plan["planned_posts"] <= POST_CEILING
        print(json.dumps(plan, indent=2))
    elif args.offline_check:
        print(json.dumps(offline(args.out), indent=2))
    else:
        print(json.dumps(live_measure(args), indent=2))


if __name__ == "__main__":
    main()
