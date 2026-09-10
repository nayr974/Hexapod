#!/usr/bin/env python3
"""Task 26 Part D cell 3: a SECOND concurrent long reply, alongside the
instrument's own busy probe.

`bench/19/partB/speak_trace.py` starts exactly one busy probe (`--busy` on the
`busy-probe` session). Cell 3 needs two replies decoding at once. Rather than
modify the instrument -- the brief says it is unchanged -- this drives a second
`/robot` turn on its own session, IMPORTING the instrument's own RobotTurn and
read_token so the auth path is the supported one and not hand-rolled.

Runs until killed by PID; prints nothing but its own lifecycle.
"""
import asyncio, pathlib, sys

HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3] / "19" / "partB"))
from speak_trace import RobotTurn, read_token, ROBOT_TOKEN_KEYS, BUSY_PROMPT  # noqa: E402

ENV = pathlib.Path("~/.config/hexapod/brain.env").expanduser()
URL = "ws://127.0.0.1:18792/robot"
SESSION = "busy-probe-2"


async def main() -> None:
    tok = read_token(ENV, ROBOT_TOKEN_KEYS)
    headers = {"Authorization": f"Bearer {tok}"} if tok else {}
    while True:
        turn = RobotTurn(URL, SESSION, headers)
        try:
            await turn.start(BUSY_PROMPT)
            print(f"second busy probe: turn started on {SESSION}", flush=True)
            await asyncio.sleep(45)
            await turn.abort()
        except Exception as exc:  # noqa: BLE001
            print(f"second busy probe: {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(2)


asyncio.run(main())
