"""Brief 407: one seal after the tools have registered.

gx10-1, 2026-11-08 (Gemma 4, block 32), three boots read from `brain.log`:
05:32:43 aligned with 11 tools (15104), REaligned at home_assistant with 15
(15744) and at roon with 23 (17056); 06:35:10 the same, 11 -> 15 -> 23
(17280); 07:37:53 10 -> 14 -> 22 (17184), the briefing family absent because
its summary row read `no_news` ("held"). The two integration families
registered on their first probe, 2 s into the scheduler's loop and after the
seal, so every boot paid two realigns, each a full re-prefill of the warm.

  1. The families whose probes answer at boot are inside the one boot seal.
  2. A probe slower than the bound is cancelled and its family arrives late,
     through `_on_tools_changed`, named on `/health.boot_seal.late_families`.
  3. An answered probe is not asked again 2 s later: `attach` arms it from its
     own backoff. A family-less integration (the briefing) is not probed.
  4. A bound of 0 is the old boot.

Part (2) of the brief, the reseal deferral, landed in 404 and is driven by
`test_404_*`; it is not rebuilt here.
"""

from __future__ import annotations

import asyncio
import inspect
import pathlib

import pytest
from brain.app import Brain, Config
from brain.context import ContextAssembler
from brain.context.align import BlockSize
from brain.integrations import Integration, IntegrationSupervisor, ProbeOutcome
from brain.integrations.supervisor import BOOT_LATE, BOOT_NO_FAMILY, BOOT_REGISTERED
from brain.tools import ToolRegistry

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.test_prefix_warm import tool

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"


class Probe:
    """A probe that answers `ok` after `delay_s`, counting its calls."""

    def __init__(self, *, ok: bool = True, delay_s: float = 0.0) -> None:
        self.ok = ok
        self.delay_s = delay_s
        self.calls = 0

    async def __call__(self) -> ProbeOutcome:
        self.calls += 1
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        return ProbeOutcome.reachable("up") if self.ok else ProbeOutcome.down("refused")


def family(name: str, count: int):
    return lambda: [tool(f"{name}_{i}", family=name) for i in range(count)]


def house(registry: ToolRegistry, *, ha: Probe, roon: Probe, briefing: Probe):
    """The live shape: two family-owning integrations and the family-less one."""
    return IntegrationSupervisor(
        [
            Integration(name="home_assistant", probe=ha,
                        families={"home_assistant": family("home_assistant", 4)}),
            Integration(name="roon", probe=roon, families={"roon": family("roon", 8)}),
            Integration(name="briefing", probe=briefing, families={}),
        ],
        registry=registry,
    )


def a_brain(*, budget_s: float = 2.0) -> Brain:
    """An unsealed brain with the core families registered, as `start()` has
    them just above the seal."""
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A))
    brain.config.prefix_warm = False
    brain.config.integration_boot_probe_s = budget_s
    brain.tools = ToolRegistry()
    brain.tools.register_family("camera", [tool("camera", family="camera")])
    brain.tools.register_family("rest", [tool("rest", family="rest")])
    brain.block_size = BlockSize(8, "env", "a tiny block, so the test can count")
    brain.assembler = ContextAssembler(PROMPTS, block=8, count_tokens=lambda t: len(t.split()))

    def counter(specs=None):
        use = brain.warm_tool_specs() if specs is None else specs
        extra = 40 * len(use or ())
        return lambda text: len(text.split()) + extra

    brain.prefix_token_counter = counter  # type: ignore[method-assign]
    return brain


async def boot(brain: Brain) -> None:
    """`Brain.start()`'s seal, in its own order (asserted on the source below)."""
    await brain._probe_integrations_at_boot()
    brain._render_prelude()
    brain._align()
    brain._note_boot_seal()
    brain.tools.subscribe(brain._on_tools_changed)


@pytest.mark.asyncio
async def test_the_families_whose_probes_answer_at_boot_are_inside_the_one_seal():
    brain = a_brain()
    probes = dict(ha=Probe(), roon=Probe(), briefing=Probe())
    brain.integrations = house(brain.tools, **probes)

    await boot(brain)

    assert len(brain.tools) == 2 + 4 + 8
    assert len(brain.aligned_tool_specs or ()) == len(brain.tools), (
        "the boot seal counts every family a boot-time probe registered")
    assert brain._realign_task is None, "and no realign follows the boot seal"
    seal = brain.boot_seal
    assert seal["tools"] == seal["registry_tools"] == 14
    assert seal["families"] == ["camera", "home_assistant", "rest", "roon"]
    assert seal["late_families"] == []
    outcomes = {n: o["outcome"] for n, o in seal["probes"]["probes"].items()}
    assert outcomes == {"home_assistant": BOOT_REGISTERED, "roon": BOOT_REGISTERED,
                        "briefing": BOOT_NO_FAMILY}
    assert seal["probes"]["probes"]["roon"]["tools"] == 8
    assert probes["briefing"].calls == 0, "a family-less probe changes no seal"


@pytest.mark.asyncio
async def test_a_probe_slower_than_the_bound_arrives_late_and_is_named():
    brain = a_brain(budget_s=0.05)
    slow = Probe(delay_s=5.0)
    brain.integrations = house(brain.tools, ha=Probe(), roon=slow, briefing=Probe())

    await boot(brain)

    assert brain.boot_seal["probes"]["late"] == ["roon"]
    assert brain.boot_seal["probes"]["probes"]["roon"]["outcome"] == BOOT_LATE
    assert "roon" not in brain.tools.families()
    assert len(brain.aligned_tool_specs or ()) == 2 + 4

    # The scheduler's first probe answers; the family is a real late arrival.
    slow.delay_s = 0.0
    await brain.integrations.runner("roon").probe_once()
    assert brain._realign_task is not None
    await brain._realign_task
    assert len(brain.aligned_tool_specs or ()) == len(brain.tools) == 14
    late = brain.boot_seal["late_families"]
    assert [entry["family"] for entry in late] == ["roon"]
    assert late[0]["turn_tools"] == 14


class Scheduler:
    def __init__(self) -> None:
        self.delays: dict[str, float] = {}

    def add_job(self, spec, handler, delay_s=None) -> None:
        self.delays[spec.name] = delay_s

    def schedule_in(self, name, delay_s) -> None:  # pragma: no cover - not fired here
        self.delays[name] = delay_s


@pytest.mark.asyncio
async def test_an_answered_probe_is_armed_from_its_backoff_and_a_late_one_as_before():
    registry = ToolRegistry()
    supervisor = house(registry, ha=Probe(), roon=Probe(delay_s=5.0), briefing=Probe())
    await supervisor.probe_at_boot(0.05)
    sched = Scheduler()
    supervisor.attach(sched)

    ha = supervisor.runner("home_assistant")
    assert sched.delays["integration_home_assistant"] == ha.next_probe_s
    assert ha.next_probe_s > 60, "a reachable integration waits the healthy interval"
    assert sched.delays["integration_roon"] == supervisor.first_probe_s + supervisor.stagger_s
    assert sched.delays["integration_briefing"] == (
        supervisor.first_probe_s + 2 * supervisor.stagger_s)


@pytest.mark.asyncio
async def test_an_unreachable_integration_at_boot_registers_nothing_and_retries_on_its_ladder():
    registry = ToolRegistry()
    supervisor = house(registry, ha=Probe(ok=False), roon=Probe(), briefing=Probe())
    boot_record = await supervisor.probe_at_boot(1.0)
    assert boot_record["probes"]["home_assistant"]["outcome"] == "unreachable"
    assert "home_assistant" not in registry.families()
    sched = Scheduler()
    supervisor.attach(sched)
    assert sched.delays["integration_home_assistant"] == 10.0


@pytest.mark.asyncio
async def test_a_bound_of_zero_is_the_old_boot():
    brain = a_brain(budget_s=0.0)
    probes = dict(ha=Probe(), roon=Probe(), briefing=Probe())
    brain.integrations = house(brain.tools, **probes)

    await boot(brain)

    assert probes["ha"].calls == probes["roon"].calls == 0
    assert brain.boot_seal["tools"] == 2
    assert sorted(brain.boot_seal["probes"]["late"]) == ["home_assistant", "roon"]


def test_start_builds_and_probes_the_integrations_above_the_seal():
    source = inspect.getsource(Brain.start)
    assert source.count("self.integrations = self._build_integrations()") == 1
    build = source.index("self.integrations = self._build_integrations()")
    probe = source.index("await self._probe_integrations_at_boot()")
    align = source.index("await self._align_at_boot()")  # 488 (3): off the loop
    note = source.index("self._note_boot_seal()")
    subscribe = source.index("self.tools.subscribe(self._on_tools_changed)")
    briefing = source.index("apply_briefing_family(self.tools")
    assert briefing < build < probe < align < note < subscribe


def test_the_bound_is_a_knob_and_defaults_to_the_first_probe_s_wait():
    from brain.integrations import BOOT_PROBE_BUDGET_S, FIRST_PROBE_S

    assert BOOT_PROBE_BUDGET_S == FIRST_PROBE_S == 2.0
    assert Config.from_env({"BRAIN_INTEGRATION_BOOT_PROBE_S": "0"}).integration_boot_probe_s == 0
