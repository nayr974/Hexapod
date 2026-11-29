"""Task 57 B: bounded progress, never infer convergence from missing usage."""
from pathlib import Path

import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.gateway import UsageDelta

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401


class Gateway:
    def __init__(self, cached):
        self.cached = iter(cached)
        self.requests = []

    async def stream_turn(self, req):
        self.requests.append(req)
        value = next(self.cached)
        if value is not None:
            yield UsageDelta(prompt_tokens=4817, cached_tokens=value, completion_tokens=1)


@pytest.mark.asyncio
@pytest.mark.parametrize('values,passes,status', [
    ([0, 3200, 3200], 3, 'stable'), ([3200, 3200], 2, 'stable'),
    ([0, 1600, 3200], 3, 'incomplete_at_cap'), ([None], 1, 'usage_unavailable'),
])
async def test_resealed_warm_stops_only_on_observed_progress(values, passes, status):
    root = Path(__file__).resolve().parents[1] / 'prompts'
    obj = Brain(Config(prompts_root=str(root), tier_a_url=OFFLINE_TIER_A))
    obj.assembler = ContextAssembler(root)
    obj.gateway = Gateway(values)
    result = await obj.warm_prefix(repeat=True)
    assert len(obj.gateway.requests) == passes
    assert result['pass_state'] == status
    assert result['pass_count'] == passes
    assert [p['cached_tokens'] for p in result['passes']] == values


@pytest.mark.asyncio
@pytest.mark.parametrize('repeat,fail_at,expected,ok,state', [
    (False, 1, 2, True, 'single_pass'),
    (True, 1, 3, True, 'stable'),
    (True, 3, 3, False, 'incomplete_at_cap'),
])
async def test_shape_fallback_is_real_bounded_and_never_false_success(
    repeat, fail_at, expected, ok, state,
):
    from brain.gateway import EngineError
    class Refusal(Gateway):
        async def stream_turn(self, req):
            self.requests.append(req)
            if len(self.requests) == fail_at:
                raise EngineError('shape refused', tier='a', status_code=400, body='refused')
            value = len(self.requests) * 800 if fail_at == 3 else 1600
            yield UsageDelta(prompt_tokens=4817, cached_tokens=value, completion_tokens=1)
    root = Path(__file__).resolve().parents[1] / 'prompts'
    obj = Brain(Config(prompts_root=str(root), tier_a_url=OFFLINE_TIER_A))
    obj.assembler = ContextAssembler(root)
    obj.gateway = Refusal([])
    result = await obj.warm_prefix(repeat=repeat)
    assert len(obj.gateway.requests) == expected
    assert result['ok'] is ok
    assert result['pass_state'] == state
    assert obj._warm_sealed_tail is False
    if fail_at == 1:
        assert result['passes'][0]['state'] == 'interrupted'
        assert not result['passes'][1]['sealed_tail']


@pytest.mark.asyncio
async def test_cache_regression_is_distinct_from_stable():
    root = Path(__file__).resolve().parents[1] / 'prompts'
    obj = Brain(Config(prompts_root=str(root), tier_a_url=OFFLINE_TIER_A))
    obj.assembler = ContextAssembler(root)
    obj.gateway = Gateway([3200, 1600])
    result = await obj.warm_prefix(repeat=True)
    assert result['pass_state'] == 'regressed'
    assert result['pass_count'] == 2


def test_pass_knob_defaults_clamps_and_rejects_non_numeric():
    assert Config.from_env({}).prefix_warm_max_passes == 3
    assert Config.from_env({'BRAIN_PREFIX_WARM_MAX_PASSES': '0'}).prefix_warm_max_passes == 1
    assert Config.from_env({'BRAIN_PREFIX_WARM_MAX_PASSES': '9'}).prefix_warm_max_passes == 3
    with pytest.raises(ValueError):
        Config.from_env({'BRAIN_PREFIX_WARM_MAX_PASSES': 'oops'})


@pytest.mark.asyncio
@pytest.mark.parametrize('refuse,expected', [(False, 1), (True, 2)])
async def test_single_pass_rollback_keeps_warming_and_original_shape_fallback(refuse, expected):
    from brain.gateway import EngineError
    class Rollback(Gateway):
        async def stream_turn(self, req):
            self.requests.append(req)
            if refuse and len(self.requests) == 1:
                raise EngineError('shape', tier='a', status_code=400, body='refused')
            yield UsageDelta(prompt_tokens=1617, cached_tokens=1600, completion_tokens=1)
    root = Path(__file__).resolve().parents[1] / 'prompts'
    obj = Brain(Config(prompts_root=str(root), prefix_warm_max_passes=1,
                       tier_a_url=OFFLINE_TIER_A))
    obj.assembler = ContextAssembler(root)
    obj.gateway = Rollback([])
    result = await obj.warm_prefix(repeat=True)
    assert result['ok'] is True and result['pass_state'] == 'single_pass'
    assert len(obj.gateway.requests) == expected
