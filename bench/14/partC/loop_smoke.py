"""One whole `mind_appraise` tick, live, on a scratch store.

The same handler the scheduler calls (`MindLoop.tick_appraise`), the real
`ModelGateway` against Tier A, and a store in a temporary directory -- never
the brain's own. Nothing is submitted to the run engine (`engine=None`), so
nothing reaches the robot and no turn is taken.

    uv run python bench/14/partC/loop_smoke.py
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import tempfile
import time

from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.mind_loop import residents
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.common import iso

from mind import mood as mood_engine


async def main() -> None:
    now = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        store = Store.open(pathlib.Path(tmp) / "smoke.db")
        store.set(
            "state", "room_now",
            {"json": {"ts": iso(now), "camera_ok": True, "people": 1, "unknowns": 0,
                      "names": ["Ryan"]}},
            writer="bench",
        )
        store.append(
            "turns",
            {"session_id": "reachy", "role": "user", "source": "voice", "speaker": "Ryan",
             "text": "have you seen the little plant that was on the sill?"},
            writer="bench",
        )
        gateway = ModelGateway(
            GatewayConfig(
                a=TierConfig(base_url="http://127.0.0.1:8000", served_model_name="tier-a"),
                b=TierConfig(base_url="http://127.0.0.1:8004", served_model_name="tier-b"),
            )
        )
        loop = MindLoop(
            store=store, gateway=gateway,
            config=MindConfig(enabled=True, intent_enabled=False),
        )
        print("engine ticks:")
        for name, fn in (("mood", loop.tick_mood), ("soma", loop.tick_soma),
                         ("drives", loop.tick_drives), ("taste", loop.tick_taste),
                         ("rhythm", loop.tick_rhythm), ("route", loop.tick_route)):
            t = time.monotonic()
            await fn()
            print(f"  mind_{name}: {(time.monotonic() - t) * 1000:.0f} ms")
        print("residents:", json.dumps(await loop.tick_residents()))
        # The residents job mines from MAX(id), so the utterance above is the
        # cursor rather than an item; add one after it so HEARD is non-empty.
        store.append(
            "turns",
            {"session_id": "reachy", "role": "user", "source": "voice", "speaker": "Ryan",
             "text": "it was there this morning"},
            writer="bench",
        )
        residents.mine_utterances(store, time.time())
        from brain.mind_loop import brief as brief_mod

        text, meta = brief_mod.build(store, time.time())
        print(f"\n--- the brief ({len(text)} chars, present={meta['present']}) ---\n{text}\n---")
        for n in (1, 2):
            t = time.monotonic()
            got = await loop.tick_appraise()
            print(f"appraise #{n}: {(time.monotonic() - t) * 1000:.0f} ms {json.dumps(got)}")
        print("\nhealth.mind:", json.dumps(loop.health(), indent=1, default=str))
        rows = store.query("ledger", order="id asc")
        print("\nledger rows written:",
              json.dumps([{"source": r["source"], "event": r["json"].get("event")} for r in rows]))
        await gateway.aclose()
        store.close()
        assert mood_engine.STATE  # the engine module is the one under test


if __name__ == "__main__":
    asyncio.run(main())
