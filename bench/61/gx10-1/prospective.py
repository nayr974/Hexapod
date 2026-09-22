"""Task 61 B: prospective thinking-budget pairs on one stable cached prompt.

Run only through the Task 61 supervised window.  The Task 60 runner supplies
the serving-boot, onset, production-run, memory, metrics and terminal-stream
guards; this file supplies the corrected prospective schedule.
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK60 = HERE.parents[1] / "60" / "gx10-1"
sys.path.insert(0, str(TASK60))

from run import Abort, Bench, utc  # noqa: E402
from suite import body, sha  # noqa: E402


class Prospective(Bench):
    """Two profiles, at most ten warm passes and six measured pairs each."""

    def __init__(self, out: Path, label: str) -> None:
        super().__init__(out, label)
        self.max_posts = 80

    async def once(self, *args, **kwargs):
        if self.posts >= self.max_posts:
            raise Abort(f"{self.max_posts} Task 61 B generation POST ceiling")
        return await super().once(*args, **kwargs)

    async def stream(self, request, row):
        # httpx's 60 s timeout is per I/O phase.  The manifest requires one
        # wall deadline around the whole request, including a slow stream.
        async with asyncio.timeout(60):
            return await super().stream(request, row)

    async def stable_prompt(self, profile: str, continuation: bool) -> tuple[dict, list]:
        # The namespace is fixed for the entire profile.  Measured arms differ
        # only by thinking_token_budget; neither gets a private cache seed.
        request = body(
            self.fixture,
            "reasoning",
            f"{self.label}-{profile}-shared-v2",
            budget=False,
            continuation=continuation,
        )
        warms = []
        for index in range(1, 11):
            probe = copy.deepcopy(request)
            probe["max_tokens"] = 1
            row = await self.once(
                probe, "reasoning", "warm",
                pair=f"{profile}-prepare", arm=str(index),
                continuation=continuation,
            )
            row["prospective_protocol"] = "v2"
            row["prospective_profile"] = profile
            warms.append(row)
            # The serving boot's verified cache block is 1,600 tokens.  A
            # request can cache only complete blocks before its last prompt
            # token, so readiness means reaching the eligible-block target;
            # the Task 60 9600,9600,17600 trajectory proves that equality
            # alone can be a premature plateau.
            eligible = ((row["prompt_tokens"] - 1) // 1600) * 1600
            row["eligible_cached_tokens"] = eligible
            if (len(warms) >= 2 and not warms[-2]["exclusions"]
                    and not warms[-1]["exclusions"]
                    and warms[-2]["cached_tokens"] == warms[-1]["cached_tokens"]
                    and warms[-1]["cached_tokens"] == eligible):
                return request, warms
        raise Abort(f"{profile} cache did not stabilize within ten passes")

    async def run_profile(self, profile: str, continuation: bool) -> None:
        request, warms = await self.stable_prompt(profile, continuation)
        stable_cached = warms[-1]["cached_tokens"]
        stable_prompt = warms[-1]["prompt_tokens"]
        for repeat in range(6):
            pair = f"{profile}-budget-{repeat + 1}"
            order = ("present", "absent") if repeat % 2 == 0 else ("absent", "present")
            measured = []
            for arm in order:
                candidate = copy.deepcopy(request)
                if arm == "present":
                    candidate["thinking_token_budget"] = 21
                row = await self.once(
                    candidate, "reasoning", "prospective_budget",
                    pair=pair, arm=arm, continuation=continuation,
                )
                row["preparation_rows"] = [w["number"] for w in warms]
                row["preparation_cache_trajectory"] = [w["cached_tokens"] for w in warms]
                row["stable_cached_tokens"] = stable_cached
                row["body_without_budget_sha256"] = sha(
                    {k: v for k, v in candidate.items() if k != "thinking_token_budget"})
                if row["prompt_tokens"] != stable_prompt:
                    row["exclusions"].append("prompt count changed after preparation")
                if row["cached_tokens"] != stable_cached:
                    row["exclusions"].append("cache grew or changed after preparation")
                measured.append(row)
                self.save()
            reasons = [reason for row in measured for reason in row["exclusions"]]
            if measured[0]["body_without_budget_sha256"] != measured[1]["body_without_budget_sha256"]:
                reasons.append("bodies differ beyond thinking_token_budget")
            if measured[0]["prompt_tokens"] != measured[1]["prompt_tokens"]:
                reasons.append("measured prompt token mismatch")
            if measured[0]["cached_tokens"] != measured[1]["cached_tokens"]:
                reasons.append("cache changed across measured pair")
            if any(row.get("objective_pass") is not True for row in measured):
                reasons.append("quality oracle failed")
            self.pairs.append({
                "pair": pair,
                "profile": profile,
                "rows": [row["number"] for row in measured],
                "stable_prompt_tokens": stable_prompt,
                "stable_cached_tokens": stable_cached,
                "exclusions": reasons,
            })
            self.save()

    async def run(self) -> None:
        import httpx
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60, connect=3), trust_env=False,
        ) as self.client:
            await self.run_profile("ordinary", continuation=False)
            await self.run_profile("continuation", continuation=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    bench = None
    try:
        bench = Prospective(args.out, args.label)
        asyncio.run(bench.run())
        status = "completed"
    except Exception as exc:  # retain every partial row; the window does not retry
        status = f"{type(exc).__name__}: {exc}"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "status.json").write_text(json.dumps({
        "status": status,
        "utc": utc(),
        "posts": bench.posts if bench else 0,
    }, indent=2))
    print(status, flush=True)
    if status != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
