"""Task 57 A: a configured budget must not enable the disabled-thinking path."""

import pytest
from brain.gateway.gateway import _body
from brain.gateway.types import CompletionRequest, TierConfig, TurnRequest

#: THE TEST OWNS ITS OWN ADDRESS. `GatewayConfig.default()` used to supply one
#: and was removed: there is no code default for a service URL (147 B.2). The
#: address is irrelevant here -- `_body` never dials, it builds a request body
#: out of the served model name and the request -- so it is spelled out rather
#: than borrowed from production.
TIER_A = TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-a")


@pytest.mark.parametrize("request_type,stream", [(TurnRequest, True), (CompletionRequest, False)])
@pytest.mark.parametrize("thinking", [False, True])
@pytest.mark.parametrize("budget", [None, 0, 21, 1200])
def test_thinking_budget_requires_thinking(request_type, stream, thinking, budget):
    request = request_type(
        tier="a", priority=0, deadline_s=None,
        messages=[{"role": "user", "content": "Hello"}],
        thinking=thinking, thinking_budget=budget,
    )
    body = _body(TIER_A, request, stream=stream)
    assert body["chat_template_kwargs"] == {"enable_thinking": thinking}
    if thinking and budget:
        assert body["thinking_token_budget"] == budget
    else:
        assert "thinking_token_budget" not in body
