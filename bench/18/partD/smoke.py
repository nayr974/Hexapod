"""Task 18 Part D's derived tables: the registry, the jobs, the live status.

Run from the repo root with the workspace venv:

    .venv/bin/python bench/18/partD/smoke.py > bench/18/partD/smoke.txt

Nothing here probes anything. `build_integrations` reads the credentials file
and constructs the three integrations; it opens no socket (task 12 Part D: the
first probe is a scheduler job, never a build). The store is a temporary file.
"""

from __future__ import annotations

import datetime as _dt
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from brain.integrations import build_integrations
from brain.integrations import briefing as briefing_module
from brain.integrations import roon as roon_module
from brain.mind_loop import briefing_music
from brain.scheduler import FakeTime, build_scheduler
from brain.store import Store
from mind import briefing as briefing_engine
from mind import faculties as faculties_mod
from mind import music as music_engine
from mind import nightly as nightly_mod
from brain.tools import ToolRegistry

TZ = ZoneInfo("America/Vancouver")


async def noop() -> None:
    return None


class Mind:
    def __init__(self, store) -> None:
        self.store = store

    def now(self) -> float:
        return 0.0


def main() -> None:
    print("# Task 18 Part D smoke, %s" % _dt.datetime.now(TZ).isoformat(timespec="seconds"))

    print("\n## the registry (mind.faculties.assemble)")
    print("| order | faculty | tier | pri | timeout s | deps |")
    print("|---|---|---|---|---|---|")
    for f in faculties_mod.assemble():
        mark = " <-- Part D" if f.name in ("briefing", "music") else ""
        print(f"| {f.order} | `{f.name}` | {f.tier} | {f.priority} | {f.timeout_s:g} | "
              f"{', '.join(f.deps) or '--'} |{mark}")
    print("skipped:", faculties_mod.skipped())

    with tempfile.TemporaryDirectory() as tmp:
        store = Store.open(Path(tmp) / "hexapod.db")
        time = FakeTime(_dt.datetime(2026, 9, 7, 9, 0, tzinfo=TZ))
        sched = build_scheduler(store=store, rewarm=noop, time=time)
        supervisor = build_integrations(registry=ToolRegistry(), store=store, clock=time.now)
        armed = supervisor.attach(sched)
        registered = briefing_music.register_jobs(sched, Mind(store))

        print("\n## the jobs")
        print("| job | schedule | misfire | quiet | wall cap s | owner |")
        print("|---|---|---|---|---|---|")
        for name in (*armed, *registered):
            spec = sched.spec(name)
            owner = "mind_loop" if name in registered else "integrations"
            print(f"| `{name}` | {spec.cron or 'armed'} | {spec.misfire} | "
                  f"{str(spec.quiet).lower()} | {spec.wall_cap_s:g} | {owner} |")
            nxt = sched.next_fire(name)
            if spec.cron:
                print(f"|  |  |  |  | next fire | {nxt.isoformat()} |")

        print("\n## live status on this box (constructed, not probed)")
        env = supervisor.env
        print(f"- credentials file: {env.path} exists={env.exists}")
        for runner in supervisor:
            status = runner.status
            integration = runner.integration
            if integration.name == briefing_module.NAME:
                what = f"{len(integration.probe.sources)} source(s) configured"
            elif integration.name == roon_module.NAME:
                what = ("core " + integration.probe.address
                        if isinstance(integration.probe, roon_module.RoonProbe)
                        else "no ROON_CORE: the address-less path")
            else:
                what = "n/a"
            print(f"- {status.name}: reachable={status.reachable} (never probed here), "
                  f"{what}, family={status.family}")
        reader = roon_module.now_playing(env)
        print(f"- roon now-playing reader: zone={reader.zone!r} "
              f"stubbed={reader.stubbed} ({roon_module.NOT_BUILT})")
        store.close()

    print("\n## the constants Part D carries")
    for name, value, cite in [
        ("briefing FETCH_CRON", briefing_module.FETCH_CRON, "re-derived, task 12 D.3"),
        ("briefing CACHE_KEY", briefing_module.CACHE_KEY, "task 18 Part D"),
        ("briefing ITEM_LIMIT", briefing_engine.ITEM_LIMIT, "s21 'top 30'"),
        ("briefing STORIES", f"{briefing_engine.STORIES_MIN}-{briefing_engine.STORIES_MAX}",
         "s21 '5-7 stories'"),
        ("briefing MODEL_TIMEOUT_S", briefing_engine.MODEL_TIMEOUT_S, "s21 'timeout 60'"),
        ("briefing FRESH_S", briefing_engine.FRESH_S, "new design, two fetch cadences"),
        ("briefing NO_NEWS", briefing_engine.NO_NEWS, "REWRITE-PLAN 6.4"),
        ("briefing SENTINEL", briefing_engine.SENTINEL, "s21, verbatim"),
        ("briefing NOT_CARRIED", briefing_engine.NOT_CARRIED, "s21, with the reason"),
        ("music SCROBBLE_CRON", briefing_music.SCROBBLE_CRON, "s1.1 '*/10 6-23'"),
        ("music ZONE_DEFAULT", roon_module.ZONE_DEFAULT, "s22 'default Office'"),
        ("music NOW_TIMEOUT_S", roon_module.NOW_TIMEOUT_S, "s22 '30 s'"),
        ("music DIGEST_ROWS", music_engine.DIGEST_ROWS, "s4.2 s4 'last 12'"),
        ("music LOG_KEEP", music_engine.LOG_KEEP, "s22 'ring 500', as a read window"),
        ("music LEDGER_SOURCE", music_engine.LEDGER_SOURCE, "schema, no migration"),
    ]:
        print(f"- {name} = {value!r}  ({cite})")

    print("\n## the faculties Part D owns")
    for name in ("briefing", "music"):
        f = nightly_mod.get(name)
        print(f"- {name}: tier {f.tier}, priority {f.priority}, order {f.order}, "
              f"deps {f.deps}, timeout {f.timeout_s:g}s")


if __name__ == "__main__":
    main()
