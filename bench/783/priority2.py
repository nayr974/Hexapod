"""Brief 783 step 3, priority read 2: one slot frees at a time, so the waiting
queue's ORDER shows. lows 0-3 run (max_tokens 150/450/750/1050), lows 4-5 wait
(sent at 1 s), high (priority 0) sent at 2 s. FIFO would start low4, low5, high;
priority starts high first. usage: python -I priority2.py <base_url> <out.json>"""
import asyncio, json, sys, time
import httpx
BASE, OUT = sys.argv[1], sys.argv[2]
res = {}
async def one(c, tag, prio, mt, t0):
    b = {"model": "tier-b", "messages": [{"role": "user", "content": f"Write a long story ({tag})."}],
         "priority": prio, "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": mt,
         "ignore_eos": True, "stream": True}
    sent = time.monotonic() - t0; first = None
    async with c.stream("POST", f"{BASE}/v1/chat/completions", json=b) as s:
        async for line in s.aiter_lines():
            if first is None and line.startswith("data: ") and '"content"' in line:
                first = time.monotonic() - t0
    res[tag] = {"priority": prio, "sent_s": round(sent, 3), "first_s": round(first, 3), "done_s": round(time.monotonic() - t0, 3)}
async def main():
    async with httpx.AsyncClient(timeout=300) as c:
        t0 = time.monotonic(); ts = []
        for i, mt in enumerate((150, 450, 750, 1050)):
            ts.append(asyncio.create_task(one(c, f"low{i}", 10, mt, t0)))
        await asyncio.sleep(1.0)
        ts += [asyncio.create_task(one(c, f"low{i}", 10, 300, t0)) for i in (4, 5)]
        await asyncio.sleep(1.0)
        ts.append(asyncio.create_task(one(c, "high", 0, 40, t0)))
        await asyncio.gather(*ts)
    order = sorted(("low4", "low5", "high"), key=lambda k: res[k]["first_s"])
    print("PRIORITY-ORDER", "YES" if order[0] == "high" else "NO", order, json.dumps(res))
    json.dump(res, open(OUT, "w"), indent=1)
asyncio.run(main())
