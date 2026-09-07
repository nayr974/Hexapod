#!/usr/bin/env python3
"""What the box will do after the stamps are cleared and the brain restarts.

Task 18 Part F.7. This is a dry run of the arming, on a throwaway store with
the live night's stamps recreated -- the 18 faculties of 2026-09-06 stamped
`success`, less the three `clear_stamp.py` deletes. It answers, in the code's
own words rather than by reading it:

  * does `attach` arm the mid-window resume, and for which target date;
  * which faculties `missing_for` reports for that date;
  * what `BRAIN_NIGHTLY_ONCE_AT` arms, and what target date its window takes;
  * what the cron window's next fire is (it must be untouched: tonight 01:45).

    uv run python bench/18/partF7/40-plan-the-rerun.py [--restart "02:30"]

Nothing here touches the live store; `--restart` is the local (America/
Vancouver) time the brain is assumed to come up at.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as _dt
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from brain.scheduler import FakeTime, build_scheduler
from brain.scheduler.nightly import WINDOW_JOB, NightlyConfig, NightlyWindow
from brain.store import Store
from mind import faculties as faculty_registry
from mind.nightly import FacultyRun, NightlyPool, missing_for, stamp

TZ = ZoneInfo("America/Vancouver")
DAY = _dt.date(2026, 9, 6)
CLEARED = ("becoming", "mood_integrate", "episodic")


class Rewarm:
    async def __call__(self):
        return None


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--restart", default="02:30", help="local HH:MM the brain comes up")
    ap.add_argument("--once-at", default=None, help="BRAIN_NIGHTLY_ONCE_AT (default +5 min)")
    args = ap.parse_args()

    hh, _, mm = args.restart.partition(":")
    now = _dt.datetime(2026, 9, 7, int(hh), int(mm), tzinfo=TZ)
    once_at = args.once_at or (now + _dt.timedelta(minutes=5)).strftime("%H:%M")

    live = faculty_registry.assemble()
    with tempfile.TemporaryDirectory() as tmp:
        store = Store.open(Path(tmp) / "hexapod.db")
        for f in live:                      # the night as the box has it now
            if f.name in CLEARED:
                continue
            run = FacultyRun(name=f.name, state="done", started=0.0, ended=1.0)
            stamp(store, run, DAY, writer="bench", deps=f.deps, timeout_s=f.timeout_s)

        time = FakeTime(now)
        scheduler = build_scheduler(store=store, rewarm=Rewarm(), time=time)
        config = NightlyConfig(once_at=once_at)
        window = NightlyWindow(store=store, gateway=None, config=config,
                               pool=NightlyPool(faculties=live, size=config.size,
                                                window=config.window))
        registered = window.attach(scheduler)
        await scheduler.start(catch_up=False)

        print(f"brain comes up   {now.isoformat()}  (local, America/Vancouver)")
        print(f"BRAIN_NIGHTLY_ONCE_AT  {once_at}")
        print(f"jobs registered  {registered}")
        print(f"armed            {window.armed}")
        resume_at = scheduler.next_fire("nightly_resume")
        once_fire = scheduler.next_fire("nightly_once")
        print(f"nightly_resume   {resume_at.isoformat() if resume_at else None}")
        print(f"nightly_once     {once_fire.isoformat() if once_fire else None}")
        print(f"cron window next {scheduler.next_fire(WINDOW_JOB).isoformat()}")
        for job, fire in (("nightly_resume", resume_at), ("nightly_once", once_fire)):
            if fire is None:
                continue
            day = window.target_date(at=fire, job=job)
            missing = missing_for(store, day, window.pool.faculties())
            print(f"\n{job} at {fire.strftime('%H:%M')} local")
            print(f"  target date  {day}")
            print(f"  would run    {missing or 'nothing (every faculty is stamped)'}")
            print(f"  would skip   {len(window.pool.faculties()) - len(missing)} stamped faculties")
        await scheduler.stop()
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
