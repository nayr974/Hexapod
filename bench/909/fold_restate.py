"""BRIEF 909: do the four real fold cases still open by restating, under the
fold lap's new trailing line (`brain/turn/echo.py`, `FOLD_ALREADY_SAID`)?

Each case is run through the brain's OWN turn engine (`RunEngine`, the
`late_context` fold, the real web tool's guard and formatting, the real
prompts through `ContextAssembler`), so the fold lap's request is built by the
repo's code and not by a copy of it. Only the edges are doubles:

* request 1 (the part the robot already said) is SCRIPTED: the spoken words,
  held at their last character until the lookup has landed, so the engine
  folds at that sentence's end exactly as it did live;
* the judgement (`complete_json`) answers with the case's query;
* the web search returns the case's result (cases 3 and 4: the found results
  are NOT KNOWN from the live rows; the ones below are written to be
  consistent with each case);
* request 2 -- the fold lap -- goes to the live Tier A through the repo's
  `ModelGateway` (wire priority `INNER_LIFE_WIRE_PRIORITY`, behind his turns),
  and the model's RAW text is kept (the echo guard would otherwise drop a
  re-say before anyone saw it). Any later request is answered empty.

SIDE-EFFECT FREE: the engine's store is a temp-file `Store` in a temporary
directory removed on exit; the live store is never opened; the gateway's
ledger is in memory; the session is `bench-909`, never `reachy`.

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
        python3 -I bench/909/fold_restate.py --tier-a http://<host>:<port>/v1 \\
        [--model tier-a]

THE TEST (the brief's): the output's first sentence restates the spoken part
when it shares a proper noun with the spoken part's last sentence (a word
capitalised in both and not a common word such as "Right"), or three or more of its
content words. Case 2 is a CORRECTION ("Analogue ..., not the mail-order shop
I said") and is reported separately: a restating opening there is allowed
when it corrects.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import re
import sys
import tempfile
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

#: `python3 -I` ignores PYTHONPATH: this tree's code, not the venv's.
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / d) for d in ("brain/src", "mind/src", "body/src", "perception/src")]

from brain.context.assembly import ContextAssembler, LiveBlockSource  # noqa: E402
from brain.context.history import HistorySource  # noqa: E402
from brain.gateway import TextDelta, UsageDelta  # noqa: E402
from brain.gateway.gateway import INNER_LIFE_WIRE_PRIORITY  # noqa: E402
from brain.store import Store  # noqa: E402
from brain.tools import ToolRegistry, ToolsConfig  # noqa: E402
from brain.tools import web as web_tool  # noqa: E402
from brain.turn import ManualClock, RunEngine  # noqa: E402
from brain.turn import late_context as late_mod  # noqa: E402
from brain.turn.pacing import cut_at_first_sentence  # noqa: E402
from brain.turn.turns import Turn  # noqa: E402

SESSION = "bench-909"
PROMPTS = ROOT / "prompts"


@dataclasses.dataclass(frozen=True)
class Case:
    name: str
    his: str
    spoken: str
    query: str
    result: str
    live_fold: str
    correction: bool = False
    result_known: bool = True


CASES = (
    Case("vice-city",
         "No, the new one isn't Los Santos. It's Vice City.",
         "Right, my mistake — that's Vice City, Leonida.",
         "GTA 6 setting Vice City Leonida",
         "Grand Theft Auto VI is set in the state of Leonida, a fictional Florida "
         "with Vice City as its Miami.",
         "Vice City, in Leonida — that fictional Florida. Los Santos is the last one. "
         "You're playing the older one, then."),
    Case("analogue",
         "The records are from Analogue Productions.",
         "Analog Productions — right, the mail-order jazz shop out of New York.",
         "Analogue Productions",
         "Analogue Productions is an audiophile reissue label in Salina, Kansas, "
         "known for its jazz and blues reissues on vinyl and SACD.",
         "Analogue Productions, yeah — the jazz reissue label, not the mail-order "
         "shop I said.",
         correction=True),
    Case("saturday",
         "Guess what my Saturday mornings go to now.",
         "Saturday bank statements.",
         "Saturday morning reviewing bank statements",
         "Setting a fixed weekly time, such as Saturday morning, to go through bank "
         "and card statements helps catch errors and unknown charges early.",
         "Every Saturday, wading through the statements.",
         result_known=False),
    Case("qwen",
         "Which voice model are you on now?",
         "Qwen3 voice.",
         "Qwen3 TTS voice model",
         "Qwen3-TTS is the Qwen team's text-to-speech model family, with multilingual "
         "voices, voice cloning and voice design from a description.",
         "Qwen3-TTS.",
         result_known=False),
)

#: Words that carry no content for the three-word test.
STOP = frozenset("""
a an the and or but so of to in on at for with from by as is are was were be been
it its it's that that's this these those i i'm you you're he she we they me my your
his her our their yes yeah right oh well then there here not no just one ones
sure okay ok ah hmm every what who how why when where
""".split())
_WORD = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")


def first_sentence(text: str) -> str:
    head, rest = cut_at_first_sentence((text or "").strip() + " ")
    return (head or rest).strip()


def last_sentence(text: str) -> str:
    rest, last = (text or "").strip(), ""
    while rest:
        head, rest = cut_at_first_sentence(rest + " ")
        if not head:
            last = rest.strip()
            break
        last, rest = head.strip(), rest.strip()
    return last


def _tokens(text: str) -> list[str]:
    return _WORD.findall(text or "")


def _parts(token: str) -> list[str]:
    return [p for p in re.split(r"[-’']", token) if p]


def proper_nouns(text: str) -> dict[str, bool]:
    """Capitalised words (and their hyphen parts) -> is it the opening word.
    The common opening words ("Right", "Every") are `STOP`, left out by
    `restates`."""
    out: dict[str, bool] = {}
    for i, token in enumerate(_tokens(text)):
        for part in _parts(token):
            if part[0].isupper() and part.lower() != "i":
                out.setdefault(part.lower(), i == 0)
    return out


def content_words(text: str) -> set[str]:
    return {p.lower() for t in _tokens(text) for p in _parts(t)} - STOP


def restates(spoken: str, output: str) -> tuple[bool, str]:
    """(restates, why) by the brief's test, on the output's FIRST sentence
    against the spoken part's LAST sentence."""
    said, first = last_sentence(spoken), first_sentence(output)
    a, b = proper_nouns(said), proper_nouns(first)
    shared = sorted(w for w in a.keys() & b.keys() if w not in STOP)
    if shared:
        return True, "proper noun: " + ", ".join(shared)
    common = sorted(content_words(said) & content_words(first))
    if len(common) >= 3:
        return True, "content words: " + ", ".join(common)
    return False, "content words: " + (", ".join(common) or "none")


# ------------------------------------------------------------------ the run


Stream = Callable[[Any], AsyncIterator[Any]]


class _Gateway:
    """Request 1 scripted, the fold lap to `tier_a`, the judgement the case's."""

    def __init__(self, case: Case, tier_a: Stream) -> None:
        self.case, self.tier_a = case, tier_a
        self.engine: Any = None
        self.go: asyncio.Event | None = None
        self.requests: list[Any] = []
        self.raw = ""

    async def complete_json(self, req: Any) -> dict[str, str]:
        return {"web_query": self.case.query, "memory_query": ""}

    def stream_turn(self, req: Any) -> AsyncIterator[Any]:
        self.requests.append(req)
        n = len(self.requests)
        if n == 1:
            return self._spoken()
        if n == 2:
            return self._fold(dataclasses.replace(req, wire_priority=INNER_LIFE_WIRE_PRIORITY))
        return self._empty()

    async def _spoken(self) -> AsyncIterator[Any]:
        said = self.case.spoken
        yield TextDelta(text=said[:-1])
        self.go.set()
        for lookup in list(self.engine.late_context.holding.every()):
            if lookup.task is not None:
                await asyncio.gather(lookup.task, return_exceptions=True)
        yield TextDelta(text=said[-1] + " This sentence is never spoken. ")
        yield UsageDelta(prompt_tokens=0, cached_tokens=0, completion_tokens=0)

    async def _fold(self, req: Any) -> AsyncIterator[Any]:
        async for delta in self.tier_a(req):
            if isinstance(delta, TextDelta):
                self.raw += delta.text
            yield delta

    async def _empty(self) -> AsyncIterator[Any]:
        yield UsageDelta(prompt_tokens=0, cached_tokens=0, completion_tokens=0)

    async def aclose(self) -> None:
        pass


def _count(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


async def run_case(case: Case, tier_a: Stream, *, db: Path) -> dict[str, Any]:
    """One case through the engine. The fold request and the raw fold text."""
    gateway = _Gateway(case, tier_a)

    def searcher(query, *, max_results, timeout_s, route=None, page=1):
        return [{"title": case.query, "body": case.result, "href": "https://example.org/909"}]

    #: The real search tool, its executor held until request 1 is writing, so
    #: the result lands mid-reply (a fold) and not before it (the tail).
    go = asyncio.Event()
    gateway.go = go

    def gated(tool: Any) -> Any:
        if tool.name != "web_search":
            return tool
        run = tool.executor

        async def executor(args: Any, ctx: Any) -> Any:
            await go.wait()
            return await run(args, ctx)
        return dataclasses.replace(tool, executor=executor)

    web = [gated(t) for t in web_tool.build(ToolsConfig.from_env({}), search=searcher)]
    with Store.open(db) as store:
        asm = ContextAssembler(PROMPTS, count_tokens=_count,
                               live=LiveBlockSource(store, count_tokens=_count),
                               history=HistorySource(store))
        asm.align(_count)
        frames: list[Any] = []
        engine = RunEngine(store=store, gateway=gateway,
                           broadcast=lambda sid, frame: frames.append(dict(frame)),
                           clock=ManualClock(1_000.0), tools=ToolRegistry(web),
                           assembler=asm, merge_window_s=0.0)
        engine.late_context = late_mod.LateContext(gateway)
        gateway.engine = engine

        async def judged(_sid: str) -> None:
            for state in list(engine.late_context._runs.values()):
                if state.judgement is not None:
                    await asyncio.gather(state.judgement, return_exceptions=True)

        engine.history_gate = judged
        await engine.submit(Turn(text=case.his, session_id=SESSION, via="voice"))
        await engine.settle()
        with contextlib.suppress(Exception):
            await engine.aclose()
    spoken = "".join(f.get("text", "") for f in frames if f.get("type") == "assistant_delta")
    fold = gateway.requests[1] if len(gateway.requests) > 1 else None
    return {"case": case, "fold_request": fold, "raw": gateway.raw, "spoken": spoken,
            "sessions": {r.tags.get("session") for r in gateway.requests}}


def report(out: dict[str, Any]) -> str:
    case = out["case"]
    first = first_sentence(out["raw"])
    hit, why = restates(case.spoken, out["raw"])
    kind = "CORRECTION case" if case.correction else "case"
    lines = [f"== {kind} {case.name}" + ("" if case.result_known else " (result written)"),
             f"   spoken : {case.spoken}",
             f"   live   : {case.live_fold}",
             f"   output : {out['raw'].strip()}",
             f"   first  : {first}",
             f"   RESTATES: {'yes' if hit else 'no'} ({why})"]
    if out["fold_request"] is None:
        lines.append("   NO FOLD LAP: the engine did not fold this case")
    return "\n".join(lines)


async def main_async(args: argparse.Namespace) -> int:
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    tier = TierConfig(base_url=args.tier_a, served_model_name=args.model)
    gw = ModelGateway(GatewayConfig(a=tier, b=tier))
    restated = 0
    try:
        with tempfile.TemporaryDirectory(prefix="bench-909-") as tmp:
            for i, case in enumerate(CASES):
                out = await run_case(case, gw.stream_turn, db=Path(tmp) / f"{i}.db")
                print(report(out), flush=True)
                hit, _ = restates(case.spoken, out["raw"])
                restated += int(hit and not case.correction)
    finally:
        await gw.aclose()
    print(f"== restating openings (correction case excluded): {restated} of "
          f"{sum(not c.correction for c in CASES)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tier-a", required=True, help="Tier A base URL, e.g. http://h:8000/v1")
    ap.add_argument("--model", default="tier-a", help="served model name")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
