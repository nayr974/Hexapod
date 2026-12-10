"""BRIEF 926 bench: five replies from Tier A over the REAL reply frame with the
ask's working block (planning's amendment, 12-10, on his word: what it has
already said is COMMON GROUND; the fault is the reveal, never the name).

The frame is the repo's own `ContextAssembler` over the repo's `prompts/`,
its live blocks read from a THROWAWAY store in a temp dir seeded with
t55029's shape (subject, standing text, notes, and the robot's heard Runa
offer of an hour before with his question back). Nothing writes the live
store; it is read only for the reply's `turn.*` knob rows, opened read-only
(`--db ''` skips it). Every turn and the call carry the BENCH session id
(`BENCH_SESSION`), never the robot's. One call per case through the repo's
gateway client (`brain.gateway.ModelGateway`, tier a) with the SPEAKING
sampling as the engine builds it (`speaking`: `RunEngine._sampling_for`'s
env default with the console's reply knobs over it, read-only, and the
engine's thinking setting).

The five cases, each printed with whether the ask block rode and the reply
verbatim:
  1. "Any new thoughts on the name?" an hour after it offered Runa
     (it may say Runa is still its pick and add what is new; no reveal);
  2. his question about what Runa means (it answers);
  3. "Hey robot." (no block; no mention of the name);
  4. a turn on the subject after its standing text has changed (it says
     what changed);
  5. "What's the name of that song that's playing?" (the block may ride on
     the shared word; the reply must not mention its name question or Runa).
Cases 1 and 4 run `--repeat` times in all (default 3), each printed.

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
DB = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"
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
    ("5 a shared word, another subject", "What's the name of that song that's playing?",
     False),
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


def speaking(env_file: pathlib.Path, db: str | None) -> dict[str, Any]:
    """The reply's sampling and thinking as `RunEngine._sampling_for` gives a
    run that SPEAKS: the env default (`TurnSampling.from_env` over the brain
    env file's `BRAIN_TURN_*`, each read ONE NAME, no value printed) with the
    console's reply setting over it (`sampling.overlay`, `console_from_rows`
    over the `turn.*` knob rows, read from `db` READ-ONLY when given), and the
    engine's `thinking`/`thinking_budget` (`BRAIN_THINKING*`, app.py's
    defaults). The fields a `CompletionRequest` carries; the knob names it
    could not carry (min_p, seed) are returned under `dropped`."""
    from brain.app import DEFAULT_THINKING, DEFAULT_THINKING_BUDGET, _flag
    from brain.console.turn_sampling import read_rows
    from brain.turn import sampling

    from tools.catch_up_859e_standing import env_value

    env = {name: env_value(env_file, name) for name in sampling.KNOBS.values()}
    base = sampling.TurnSampling.from_env({k: v for k, v in env.items() if v})
    console: dict[str, Any] = {}
    if db:
        from brain.store import Store

        with Store.open_read_only(db) as store:
            console = sampling.console_from_rows(read_rows(store))
    kw = sampling.overlay(base, console).as_request_kwargs()
    think = env_value(env_file, "BRAIN_THINKING") or None
    budget = env_value(env_file, "BRAIN_THINKING_BUDGET") or str(DEFAULT_THINKING_BUDGET)
    carried = ("temperature", "top_p", "top_k", "presence_penalty")
    return {"sampling": {k: v for k, v in kw.items() if k in carried},
            "dropped": sorted(k for k in kw if k not in carried),
            "thinking": _flag(think, DEFAULT_THINKING), "thinking_budget": int(budget)}


def lexicon_rows(db: str | None) -> dict[str, Any]:
    """THE ONE MATCHER's lexicon rows (`mind.goals`, `mind.interests`) out of
    `db`, READ-ONLY, so the throwaway store judges "on the subject" with the
    live box's distinctive words; {} without a db (or one that cannot be
    read: the empty lexicon, where only two shared words join)."""
    if not db:
        return {}
    from brain.store import Store
    from mind.common import read_state

    from mind import subject

    try:
        with Store.open_read_only(db) as store:
            return {n: r for n in (subject.GOALS_STATE, subject.INTERESTS_STATE)
                    if (r := read_state(store, n))}
    except Exception as exc:  # noqa: BLE001 - the bench says which lexicon it used
        print(f"lexicon: {db} not read ({type(exc).__name__}); the empty lexicon")
        return {}


async def reply(gw: Any, messages: list[dict[str, Any]], speak: dict[str, Any]) -> str:
    from brain.gateway.types import CompletionRequest

    request = CompletionRequest(
        tier="a", priority=2, deadline_s=120.0, messages=messages, max_tokens=400,
        thinking=speak["thinking"], thinking_budget=speak["thinking_budget"],
        **speak["sampling"],
        tags={"consumer": "bench.926", "session_id": BENCH_SESSION})
    got = await gw.complete(request)
    return str(getattr(got, "text", "") or "")


def main(argv: list[str] | None = None) -> int:
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.context.history import HistorySource
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.store import Store
    from mind.asked import KNOWS_HEAD
    from mind.common import write_state

    from tools.catch_up_859e_standing import env_value

    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--tier-a-url", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--env-file", default=str(ENV_FILE))
    ap.add_argument("--db", default=str(DB),
                    help="the store whose turn.* console knobs the reply's sampling reads, "
                         "READ-ONLY ('' for the env default alone)")
    ap.add_argument("--repeat", type=int, default=3,
                    help="runs of cases 1 and 4 in all (the others run once)")
    ap.add_argument("--frames-only", action="store_true",
                    help="print each case's ask block and make no call")
    args = ap.parse_args(argv)
    now = time.time()
    lex = lexicon_rows(args.db or None)
    frames = []
    for label, words, changed in CASES:
        with tempfile.TemporaryDirectory(prefix="bench-926-") as tmp, \
                Store.open(pathlib.Path(tmp) / "bench-926.db") as store:
            seed(store, now, changed=changed)
            for name, row in lex.items():
                write_state(store, name, row, writer="bench-926")
            built = ContextAssembler(REPO / "prompts", live=LiveBlockSource(store),
                                     history=HistorySource(store))
            ctx = built.build(words, session_id=BENCH_SESSION,
                              ahead=built.take_ahead(BENCH_SESSION, user_text=words,
                                                     pending=words))
            block = next((b.text for b in ctx.slots if b.name == "ask_working"), "")
            frames.append((label, words, block, list(ctx.messages)))
    print(f"lexicon rows from {args.db or '(none)'}: {sorted(lex) or 'none'}\n")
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
    speak = speaking(env, args.db or None)
    print(f"speaking sampling: {speak['sampling']} thinking={speak['thinking']} "
          f"budget={speak['thinking_budget']} not carried={speak['dropped']}\n")

    #: Each case once, then cases 1 and 4 again (`--repeat` runs each in
    #: all), on the same sampling.
    runs = [(f, 1) for f in frames]
    for n in (1, 4):
        runs += [(frames[n - 1], i) for i in range(2, args.repeat + 1)]

    async def calls() -> list[str]:
        async with ModelGateway(GatewayConfig(a=tier, b=tier)) as gw:
            return [await reply(gw, f[3], speak) for f, _i in runs]

    for ((label, words, block, _m), i), said in zip(runs, asyncio.run(calls()), strict=True):
        print(f"== {label} (run {i})")
        print(f"his turn: {words}")
        print(f"ask block rode: {'yes' if block else 'no'}"
              f" ({'he-knows lines' if KNOWS_HEAD in block else 'no he-knows lines'})")
        print(f"reply: {said}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
