"""Bounded offline controls for Task 61 harness rules; no live sockets."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK60 = HERE.parents[1] / "60" / "gx10-1"
sys.path.insert(0, str(TASK60))

from suite import body, build, objective, sha  # noqa: E402


def budget_body_controls() -> dict:
    fixture = build()
    for continuation in (False, True):
        absent = body(fixture, "reasoning", "task61-fixed", continuation=continuation)
        present = dict(absent, thinking_token_budget=21)
        assert present["thinking_token_budget"] == 21
        assert present["chat_template_kwargs"]["enable_thinking"] is False
        assert absent["chat_template_kwargs"]["enable_thinking"] is False
        assert "thinking_token_budget" not in absent
        assert sha({k: v for k, v in present.items() if k != "thinking_token_budget"}) == sha(absent)
    assert objective("reasoning", '{"available":75,"unit":"sample units"}')
    assert objective("reasoning", '75,"unit":"sample units"}', continuation=True)
    return {"profiles": 2, "body_difference": ["thinking_token_budget"], "oracle": "passed"}


def main() -> None:
    result = {
        "budget": budget_body_controls(),
        "status": "passed",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
