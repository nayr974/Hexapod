"""TASK 131 B1: the scene's lifespan wiring in `brain/app.py`.

The teardown half is DRIVEN: `Brain.__init__` only assigns attributes, so
`_bare_brain`'s object runs the real `shutdown()` and the real `_teardown` with
a real feed, a real task and a real store under it
(`tests/rules/test_brain_shutdown.py:129`'s pattern).

The build and attach halves are asserted on the SOURCE and are named as the
weaker check, because `Brain.start()` opens the store, builds the gateway and
spends `/tokenize` POSTs on the live engine, and `_lifespan` starts the
scheduler and the warm on top of it (`tests/test_prefix_warm.py:841` reads
source for the same reason). What they hold is the ONE property a reader cannot
see from either file alone: the hook is registered where the loop that drains
it exists, and nowhere else.
"""

from __future__ import annotations

import asyncio
import inspect

import pytest
from brain.app import Brain, Config
from brain.row_keys import ROOM_STATE_KEY
from brain.social.scene import SceneFeed, SceneTask, register
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

PERCEPTION = "perception.room"


def _bare_brain(config: Config) -> Brain:
    brain = Brain(config)
    brain.scheduler = None
    brain._warm_task = None
    brain._warm_resume = None
    return brain


# ---------------------------------------------------------------- the flag


def test_the_flag_is_OFF_in_the_dataclass_which_is_the_way_back():
    """The brief's wording. Every test helper that builds a bare `Config` must
    therefore exercise the LIVE shape (off today), which is the
    pipeline-default rule from task 84 B: a dataclass default that picks a code
    path is a fixture for twenty test files."""
    assert Config().social_scene is False


@pytest.mark.parametrize(("value", "expected"), [
    ("1", True), ("true", True), ("yes", True), ("on", True),
    ("TRUE", True), (" 1 ", True),
    ("0", False), ("false", False), ("off", False), ("no", False),
    ("", False), ("  ", False),
    # **THE POLARITY, AND IT IS THE OPPOSITE OF EVERY OLDER FLAG.** This knob
    # is read with `_on`, an ALLOWLIST, so a typo leaves the scene OFF. Read
    # with `_flag` -- the denylist every other `BRAIN_*` flag uses -- this same
    # value would turn it ON (CLAUDE.md, 2026-10-02: "a new knob uses the
    # allowlist form", after one box carried three knobs with two polarities
    # and opposite failure modes).
    ("flase", False), ("ON ;", False), ("1 maybe", False),
])
def test_the_environment_is_read_through_the_ALLOWLIST(monkeypatch, value, expected):
    monkeypatch.setenv("BRAIN_SOCIAL_SCENE", value)
    assert Config.from_env().social_scene is expected


def test_the_two_polarities_are_driven_side_by_side_on_the_same_typo():
    """The contrast, in one place, because a reader of either parser alone
    cannot see it. `_flag` fails OPEN on a typo and `_on` fails CLOSED, and the
    env file says so beside the lines."""
    from brain.app import _flag, _on

    assert _flag("flase", False) is True, "the denylist no longer fails open"
    assert _on("flase") is False, "the allowlist no longer fails closed"
    # And `_on` needs no default: unset is off, which is what a new feature is.
    assert _on(None) is False


def test_an_unset_environment_leaves_it_off(monkeypatch):
    monkeypatch.delenv("BRAIN_SOCIAL_SCENE", raising=False)
    assert Config.from_env().social_scene is False


def test_the_example_env_file_carries_the_commented_line():
    """`deploy/brain.env.example` is where an operator looks for the knob, and
    a knob with no line there is a knob only its author knows about."""
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    text = (repo / "deploy" / "brain.env.example").read_text("utf-8")
    line = [ln for ln in text.splitlines() if "BRAIN_SOCIAL_SCENE" in ln]
    assert line, "BRAIN_SOCIAL_SCENE is not in deploy/brain.env.example"
    assert all(ln.lstrip().startswith("#") for ln in line), \
        "the line must be COMMENTED: an example file that sets it turns it on"


# ------------------------------------------------------------- the teardown


@pytest.mark.asyncio
async def test_the_teardown_DETACHES_the_feed_before_it_cancels_the_drainer(tmp_path):
    """**Order, and the reason is that `Store` has no unregister.**

    The hook stays registered for the life of the store, so a teardown that
    cancelled the drainer first would leave every later `state` write pushing
    onto an unbounded queue with nothing reading it -- for the whole of
    "Waiting for application shutdown", which is where the brain's store
    closes. Detaching first makes the registration inert.

    The real `_teardown` runs here, with a real feed, a real `SceneTask.run()`
    task and a real store.
    """
    store = Store.open(tmp_path / "hexapod.db")
    brain = _bare_brain(Config())
    feed = SceneFeed()
    feed.bind_loop(asyncio.get_running_loop())
    register(store, feed)
    task = SceneTask(store, feed)
    brain.social_scene = task
    brain.social_scene_feed = feed
    brain._social_scene_task = asyncio.create_task(task.run(), name="social-scene")
    await asyncio.sleep(0)                      # let the drainer reach its await

    order: list[str] = []
    real_detach = feed.detach

    def detach() -> None:
        order.append(f"detach@{brain._shutdown_step}")
        assert not brain._social_scene_task.done(), \
            "the drainer was already cancelled when the feed was detached"
        real_detach()

    feed.detach = detach                        # type: ignore[method-assign]

    async def stop() -> None:
        order.append("stop")

    brain.stop = stop                           # type: ignore[method-assign]
    await brain.shutdown()

    assert order == ["detach@social_scene", "stop"], order
    assert brain._social_scene_task.done(), "the drainer outlived the teardown"

    # And the registration is now inert: perception's write is counted, not
    # queued. This is the property the detach exists for.
    store.set("state", ROOM_STATE_KEY, {"json": {"roster": []}}, writer=PERCEPTION)
    assert feed.describe()["after_detach"] == 1
    assert feed.queue.qsize() == 0


@pytest.mark.asyncio
async def test_a_brain_with_no_scene_tears_down_exactly_as_before():
    """The flag is off on both boxes today, so this is the live path."""
    brain = _bare_brain(Config())
    assert brain.social_scene is None and brain._social_scene_task is None
    order: list[str] = []

    async def stop() -> None:
        order.append("stop")

    brain.stop = stop                           # type: ignore[method-assign]
    await brain.shutdown()
    assert order == ["stop"]
    assert brain._shutdown_step == "stop"


# ------------------------------------- the build and the attach, on the source


def test_the_FEED_IS_REGISTERED_IN_THE_LIFESPAN_AND_NOT_IN_START():
    """The one property neither file shows on its own.

    The hook hands its notifications to a loop with `call_soon_threadsafe`, and
    the loop it must hand them to is the one draining the queue. Registered in
    `start()` the hook would be armed with `_loop` unset, so every `room_now`
    write between `start()` and the lifespan would be counted and dropped (the
    feed's own pre-bind test), and once bound it would be armed with no task
    reading it if the lifespan ever failed. Built in `start()`, attached in
    `_lifespan`: the A1-to-A3 pattern the brief names.

    Source, for the reason in this file's header; the teardown above is driven.
    """
    start = inspect.getsource(Brain.start)
    lifespan = inspect.getsource(Brain._lifespan)

    assert "SceneTask(" in start, "the scene is not built in start()"
    assert "SceneFeed()" in start, "the feed is not built in start()"
    assert "register_scene(" not in start and "register(self.store" not in start, \
        "start() registers the hook: it would arm a hook with no drainer"

    assert "bind_loop(" in lifespan, "the lifespan does not bind the loop"
    assert "register_scene(" in lifespan, "the lifespan does not register the hook"
    assert lifespan.index("bind_loop(") < lifespan.index("register_scene("), \
        "the hook is registered BEFORE the loop is bound: the writes in " \
        "between are dropped rather than queued"
    assert lifespan.index("register_scene(") < lifespan.index("social_scene.run()"), \
        "the drainer is started before the hook is registered"


def test_the_build_is_behind_the_FLAG_and_logs_whether_it_reloaded():
    """A scene built unconditionally would publish `social.scene` on a box
    where nothing asked for it, and a reload that is silent is a reload nobody
    can tell from a cold start in the step line that follows a restart."""
    start = inspect.getsource(Brain.start)
    guard = start.index("if cfg.social_scene:")
    build = start.index("SceneTask(")
    assert guard < build, "the build is not behind the flag"
    assert "social_scene.loaded" in start, \
        "the build does not log whether it reloaded the previous scene"
