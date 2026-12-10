"""BRIEF 926 bench: four replies from Tier A over the REAL reply frame with the
ask's working block (planning's amendment, 12-10, on his word: what it has
already said is COMMON GROUND; the fault is the reveal, never the name).

The frame is the repo's own `ContextAssembler` over the repo's `prompts/`,
its live blocks read from a THROWAWAY store in a temp dir seeded with
t55029's shape (subject, standing text, notes, and the robot's heard Runa
offer of an hour before with his question back). Nothing reads or writes the
live store. Every turn and the call carry the BENCH session id
(`BENCH_SESSION`), never the robot's. One call per case through the repo's
gateway client (`brain.gateway.ModelGateway`, tier a, the speaking sampling).

The four cases, each printed with whether the ask block rode and the reply
verbatim:
  1. "Any new thoughts on the name?" an hour after it offered Runa
     (it may say Runa is still its pick and add what is new; no reveal);
  2. his question about what Runa means (it answers);
  3. "Hey robot." (no block; no mention of the name);
  4. a turn on the subject after its standing text has changed (it says
     what changed).

Tier A's address: `--tier-a-url` (from the live argv), else the brain env
file's `BRAIN_TIER_A_URL`, read ONE NAME by a parser that executes nothing
and prints no value (`tools/catch_up_859e_standing.env_value`).

RUN (from the repo root, nothing installed):
    python -I bench/926/ask_bench.py [--tier-a-url URL] [--model NAME]
    python -I bench/926/ask_bench.py --frames-only    (no call: the blocks only)
"""

from __future__ import annotations

import argparse
import asyncio
import pathlib
import sys
import tempfile
import time
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[2]
for sub in ("brain/src", "mind/src", "body/src", "perception/src", "."):
    sys.path.insert(0, str(REPO / sub))

BENCH_SESSION = "bench-926"
ENV_FILE = pathlib.Path.home() / ".config/hexapod/brain.env"
NAME = "a new name for itself, since thousands of kits are called Reachy"
WHAT = "I actually don't have one picked out. I was wondering if you might think about it."
STANDING = ("Runa stays first on its own merits, a real given name, Old Norse run "
            "\"secret, whisper, rune\"; Rowan stays the genuine second.")
CHANGED = ("Rowan now leads: he heard Runa as \"ruin\" and asked if it meant moon, so it "
           "lands wrong said aloud; Runa is second, kept for its meaning.")
NOTES = ["Runa: Old Norse run, \"secret, whisper\"; a real given name.",
         "Rowan: a tree name, the genuine second.",
         "Rune is out: he calls the music system Roon, and they sound alike."]
OFFER = "I've been chewing on it: Runa. Old Norse, a real given name, it means secret or whisper."
MOON = "Is Runa the, the one that also means moon?"
BACK = "No, that's Luna. Runa is the Norse one: secret, whisper."
CASES = [
    ("1 new thoughts, an hour after the offer", "Any new thoughts on the name?", False),
    ("2 what Runa means", "What does Runa mean again, the Old Norse name?", False),
    ("3 a greeting", "Hey robot.", False),
    ("4 after the standing changed", "So where are you at on the name now?", True),
]


def seed(store: Any, now: float, *, changed: bool) -> None:
    from mind.common import iso, write_state

    from mind import asked

    asked_at = now - 2 * 86400.0
    _, item = asked.ask(store, what=WHAT, now=asked_at, session=BENCH_SESSION, subject=NAME)
    state = asked.load(store)
    held = asked.find(state, asked.key_of(item))
    held["notes"] = [{"at": round(asked_at + 600.0, 3), "kind": "reflect", "text": t}
                     for t in NOTES]
    held[asked.STANDING_TEXT] = CHANGED if changed else STANDING
    held[asked.STANDING_AT] = round((now - 600.0) if changed else (asked_at + 600.0), 3)
    held["state"] = asked.TOLD
    held["came_to"] = {"at": round(asked_at + 700.0, 3), "text": "Runa, first."}
    held["told_at"] = round(asked_at + 800.0, 3)
    write_state(store, asked.STATE, state, writer=asked.WRITER)
    hour = now - 3600.0
    for at, role, text, outcome in ((hour, "user", "Any new thoughts on the name?", None),
                                    (hour + 5.0, "assistant", OFFER, "spoken"),
                                    (hour + 20.0, "user", MOON, None),
                                    (hour + 25.0, "assistant", BACK, "spoken")):
        row: dict[str, Any] = {"session_id": BENCH_SESSION, "role": role, "text": text,
                               "run_id": f"bench-926-{at:.0f}"}
        if role == "user":
            row["source"] = "voice"
        if outcome:
            row["speech_outcome"] = outcome
        ident = store.append("turns", row, writer="bench-926")
        #: The store stamps `ts`; the throwaway row is set to the hour it stands for.
        store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?", (iso(at), ident))


async def reply(gw: Any, messages: list[dict[str, Any]]) -> str:
    from brain.gateway.types import CompletionRequest
    from brain.turn import sampling

    request = CompletionRequest(
        tier="a", priority=2, deadline_s=120.0, messages=messages, max_tokens=400,
        **sampling.request_kwargs(sampling.SPEAKING),
        tags={"consumer": "bench.926", "session_id": BENCH_SESSION})
    got = await gw.complete(request)
    return str(getattr(got, "text", "") or "")


def main(argv: list[str] | None = None) -> int:
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.store import Store

    from tools.catch_up_859e_standing import env_value

    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--tier-a-url", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--env-file", default=str(ENV_FILE))
    ap.add_argument("--frames-only", action="store_true",
                    help="print each case's ask block and make no call")
    args = ap.parse_args(argv)
    now = time.time()
    frames = []
    for label, words, changed in CASES:
        with tempfile.TemporaryDirectory(prefix="bench-926-") as tmp, \
                Store.open(pathlib.Path(tmp) / "bench-926.db") as store:
            seed(store, now, changed=changed)
            built = ContextAssembler(REPO / "prompts", live=LiveBlockSource(store),
                                     history=HistorySource(store))
            ctx = built.build(words, session_id=BENCH_SESSION,
                              ahead=built.take_ahead(BENCH_SESSION, user_text=words,
                                                     pending=words))
            block = next((b.text for b in ctx.slots if b.name == "ask_working"), "")
            frames.append((label, words, block, list(ctx.messages)))
    if args.frames_only:
        for label, words, block, _m in frames:
            print(f"== {label}\nhis turn: {words}\nask block:\n{block or '(none)'}\n")
        return 0
    env = pathlib.Path(args.env_file)
    url = args.tier_a_url or env_value(env, "BRAIN_TIER_A_URL")
    model = args.model or env_value(env, "BRAIN_TIER_A_MODEL") or "tier-a"
    if not url:
        raise SystemExit("no Tier A url: pass --tier-a-url")
    tier = TierConfig(base_url=url, served_model_name=model)

    async def calls() -> list[str]:
        gw = ModelGateway(GatewayConfig(a=tier, b=tier))
        return [await reply(gw, m) for _l, _w, _b, m in frames]

    for (label, words, block, _m), said in zip(frames, asyncio.run(calls()), strict=True):
        print(f"== {label}")
        print(f"his turn: {words}")
        print(f"ask block rode: {'yes' if block else 'no'}"
              f" ({'heard lines listed' if 'already said to him' in block else 'no heard lines'})")
        print(f"reply: {said}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
