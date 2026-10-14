#!/usr/bin/env python3
"""TASK 172 STEP 1: the two prompts, built offline through the real assembler,
rendered through the engine's own chat template, tokenised, diffed.

WHAT THIS IS AN INSTRUMENT FOR. Results 169 section 1: Ryan's voice turns run
97.4 percent cached at 812 ms; the robot's own bids (`proactive`) run 66.3
percent cached at 5,751 ms on a prompt 3,600 tokens SMALLER, and 17 of 89 land
in 10.12 to 14.85 s. Brief 172's premise is that the prompts part company
where the session history begins (~13.1k). This script does not assume that:
it builds both prompts and reports the FIRST DIFFERING TOKEN with the landmark
it falls in, so the premise is measured rather than restated.

WHAT IS PRODUCTION HERE AND WHAT IS THE FIXTURE. Production: the tool registry
as `app.py` builds it (`register_core_families` + the `rest` family over a real
`GateStack`'s scalar), `ContextAssembler` with a real `HistorySource`,
`RunEngine._tool_specs` and `RunEngine._messages_for` (the two builders
`_request_for` calls), `submit.remark_turn` for the bid, and the engine's own
`chat_template.jinja` out of the Tier A snapshot. Fixture: a synthetic session
of turns (NOT Ryan's words -- this file prints prompt text, so every word in it
is this script's own) and a temporary store.

THE COUNTER. `Brain.prefix_token_counter` counts through Tier A's `/tokenize`
in the messages form WITH THE FULL TOOL LIST, because the template renders the
tool definitions at the head (`tokenizer.py`'s docstring; results 12 measured
the no-tools/tools streams diverging at index 3 and the tool text at 1,436
tokens). Tier A is gx10-1's engine and this box does not touch it, so the
counter here is the same FORM computed locally: the real template, the real
tokenizer, `add_generation_prompt=False`, the full specs, this config's
thinking flag. The alignment is therefore padded for the same prompt shape
production pads for, which is what the divergence question needs.

Usage (from the repo root; see the header of the results file for the exact
invocation and the two venvs it joins):

    PYTHONPATH=<a venv holding jinja2>/site-packages .venv/bin/python \
        bench/172/gx10-2/prompt_diff.py
"""

from __future__ import annotations

import json
import pathlib
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[3]
#: The engine that tokenises every prompt invariant 17 is about, declared in
#: `tools/declared_tokenizers.py` with its reason.
TIER_A_REPO = "local-inference-lab/Qwen3.8-Flash-Next-NVFP4"
SESSION = "reachy"
#: The bid's own directive, L4's deliberation frame as `submit` carries it.
#: Shape only; the live one is built by `l4.words`.
FRAME = ("You may say something now, or stay silent. If nothing is worth "
         "saying, answer STAY_SILENT and nothing else.")


def tokenizer_path(repo: str) -> pathlib.Path:
    import sys

    sys.path.insert(0, str(REPO / "tools"))
    import declared_tokenizers as dt

    found = dt.resolve(repo) if hasattr(dt, "resolve") else None
    if found:
        return pathlib.Path(found)
    hub = pathlib.Path.home() / ".cache" / "huggingface" / "hub" / dt.hub_dir(repo)
    hits = sorted(hub.glob("snapshots/*/tokenizer.json"))
    if not hits:
        raise SystemExit(f"no tokenizer.json for {repo} on this box")
    return hits[0]


def render(template_text: str, messages, tools, *, enable_thinking: bool,
           add_generation_prompt: bool) -> str:
    """The engine's own template, rendered the way the ENGINE renders it.

    **THE ENVIRONMENT IS PART OF THE INSTRUMENT, AND THE FIRST CUT GOT IT
    WRONG BY 95 TOKENS.** vLLM renders through
    `transformers.apply_chat_template`, whose environment is
    `ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)` with
    `tojson` REPLACED by `json.dumps(..., ensure_ascii=False)`
    (`transformers/utils/chat_template_utils.py`). Jinja2's own `tojson` is
    `htmlsafe_json_dumps`, which escapes `<`, `>`, `&` and `'` as `\u003c` and
    friends -- and the tool descriptions in this registry are full of
    apostrophes, so a default environment inflates every tool block. Measured
    on this box: the full tool head renders 2,258 tokens under jinja2's own
    filter and 2,163 under the engine's, and the read-only head 839 either
    way, so the HEAD DELTA came out 1,419 instead of 1,324 -- the 95 tokens
    gx10-1 could not account for from its own three routes
    (local `tokenizers`, Tier A `/tokenize` on the strings, and Tier A
    rendering the template itself: 2,163/839, 2,163/839, 2,170/846, difference
    1,324 every time).

    A renderer that is not the engine's renderer is a different prompt, and
    the error was invisible from this box: every figure it produced was
    self-consistent and only the other box's engine-rendered reading
    disagreed.
    """
    import json

    import jinja2
    import jinja2.sandbox

    env = jinja2.sandbox.ImmutableSandboxedEnvironment(
        trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)
    env.filters["tojson"] = lambda obj, **kw: json.dumps(obj, ensure_ascii=False, **kw)
    env.globals["raise_exception"] = lambda msg: (_ for _ in ()).throw(RuntimeError(msg))
    tmpl = env.from_string(template_text)
    return tmpl.render(messages=messages, tools=tools,
                       enable_thinking=enable_thinking,
                       add_generation_prompt=add_generation_prompt)


def token_index_of_char(enc, char_offset: int) -> int:
    """The first token whose span reaches `char_offset`. -1 when past the end."""
    for i, (start, end) in enumerate(enc.offsets):
        if end > char_offset or (start <= char_offset < end):
            return i
    return -1


def first_difference(a_ids, b_ids) -> int:
    for i, (x, y) in enumerate(zip(a_ids, b_ids)):
        if x != y:
            return i
    return min(len(a_ids), len(b_ids))


def build() -> dict:
    from brain.context import BLOCK_TOKENS, ContextAssembler, HistorySource, LiveBlockSource
    from brain.store import Store
    from brain.social.submit import remark_turn
    from brain.turn.engine import RunEngine
    from brain.turn.gates import GateConfig, GateStack
    from brain.turn.turns import Run, Turn
    from brain.tools import register_core_families
    from brain.tools.registry import ToolRegistry
    from brain.tools.rest import build as build_rest_tools
    from tokenizers import Tokenizer

    import brain
    #: The worktree guard, run here rather than assumed: a run that resolved
    #: `brain` from another tree would be measuring another tree's prompt.
    assert str(REPO) in brain.__file__, f"brain resolved outside {REPO}: {brain.__file__}"

    tok = Tokenizer.from_file(str(tokenizer_path(TIER_A_REPO)))
    template = (tokenizer_path(TIER_A_REPO).parent / "chat_template.jinja").read_text()
    enable_thinking = False  # `BRAIN_THINKING=0`, what the live brain sends.

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="task172-"))
    store = Store.open(tmp / "hexapod.db")
    try:
        class _Gateway:
            """Not None, and never called: only SPECS are read here."""

        gateway = _Gateway()

        #: THE REGISTRY, as `app.py:2065-2190` builds it: the core families
        #: first, then `rest` over the gate stack's own scalar.
        registry = ToolRegistry()
        families = register_core_families(registry, store=store, gateway=gateway,
                                          config=None)
        gates = GateStack(config=GateConfig(), store=store, gateway=gateway)
        registry.register_family("rest", build_rest_tools(gates.rest))
        families = list(families) + ["rest"]

        specs_full = registry.specs()
        specs_ro = registry.specs(read_only=True)

        def count_tokens(text: str) -> int:
            """`tier_a_counter`'s FORM, computed locally: the templated system
            message with the full tool list, no generation prompt."""
            rendered = render(template, [{"role": "system", "content": text},
                                         {"role": "user", "content": ""}],
                              specs_full, enable_thinking=enable_thinking,
                              add_generation_prompt=False)
            return len(tok.encode(rendered, add_special_tokens=False).ids)

        #: AS `app.py:2112-2133` BUILDS IT, and the counter placement is the
        #: point: the assembler keeps its DEFAULT `approx_tokens` for the tail
        #: fit and the real counter is handed to `align()` and `seal_history()`
        #: alone (`Brain.prefix_token_counter` is passed to those two and to
        #: nothing else). Passing it to the constructor instead -- this
        #: script's first cut -- makes every tail slot count the whole tool
        #: block, so `fit_tail` reads ~14,000 tokens against a 500 budget and
        #: trims the directive to nothing: the bid's deliberation frame
        #: vanished from the prompt and the two system messages came out
        #: byte-identical, which is a fault of the fixture and not of the
        #: brain. Kept in writing because the wrong version LOOKED like a
        #: finding.
        asm = ContextAssembler(REPO / "prompts", block=BLOCK_TOKENS,
                               live=LiveBlockSource(store),
                               history=HistorySource(store))
        asm.align(count_tokens)

        #: THE FIXTURE SESSION. Synthetic, and large enough that the history
        #: region is several blocks: the question is where the prompts diverge
        #: RELATIVE to that region, so it has to exist.
        line = ("the kettle on the counter has been there since the morning and "
                "nobody has moved it, which is the sort of thing worth noticing "
                "out loud once and then leaving alone")
        for i in range(60):
            store.append("turns", {"session_id": SESSION, "role": "user",
                                   "text": f"turn {i}: {line}", "run_id": f"r{i}"},
                         writer="task172")
            store.append("turns", {"session_id": SESSION, "role": "assistant",
                                   "text": f"reply {i}: {line}", "run_id": f"r{i}"},
                         writer="task172")

        #: SEALED, as production's region is: the seal pads the region to the
        #: next whole block with the same counter that aligned the prefix
        #: below it, and an unsealed region is not the thing his 97.4 percent
        #: is measured on.
        asm.refresh_history(SESSION)
        reseed = asm.seal_history(SESSION, count_tokens)

        engine = RunEngine(store=store, gateway=gateway, assembler=asm,
                           tools=registry)

        def run_for(turn) -> object:
            run = Run(run_id="r" + "0" * 12, session_id=SESSION, turn=turn,
                      generation=0, started_at=time.time())
            return run

        voice = Turn(text="what is the kettle doing", session_id=SESSION,
                     speaker="Ryan", trigger="voice", via="voice")
        bid = remark_turn(session_id=SESSION, agenda_id="kettle", system_context=FRAME)

        out = {}
        for name, turn in (("voice", voice), ("bid", bid)):
            run = run_for(turn)
            specs = engine._tool_specs(run)
            messages = engine._messages_for(run)
            prompt = render(template, messages, specs,
                            enable_thinking=enable_thinking,
                            add_generation_prompt=True)
            enc = tok.encode(prompt, add_special_tokens=False)
            out[name] = {"turn": turn, "specs": specs, "messages": messages,
                         "prompt": prompt, "enc": enc}

        region = asm.histories.get(SESSION)
        return {"out": out, "tok": tok, "families": families, "reseed": reseed,
                "template": template,
                "specs_full": specs_full, "specs_ro": specs_ro,
                "registry": registry, "asm": asm, "region": region,
                "block": BLOCK_TOKENS}
    finally:
        store.close()


def main() -> int:
    built = build()
    out, tok = built["out"], built["tok"]
    BLOCK = built["block"]
    asm, region = built["asm"], built["region"]
    voice, bid = out["voice"], out["bid"]

    print("== the registry ==")
    print(f"families: {', '.join(built['families'])}")
    names_full = [s["function"]["name"] for s in built["specs_full"]]
    names_ro = [s["function"]["name"] for s in built["specs_ro"]]
    print(f"specs()            : {len(names_full)} tool(s): {', '.join(names_full)}")
    print(f"specs(read_only=1) : {len(names_ro)} tool(s): {', '.join(names_ro)}")
    print(f"offered to a bid but NOT to a voice turn: "
          f"{sorted(set(names_ro) - set(names_full)) or '-'}")
    print(f"offered to a voice turn but NOT to a bid: "
          f"{sorted(set(names_full) - set(names_ro)) or '-'}")
    print()
    print("per-tool spec cost (tokens of its own JSON, as the template emits it):")
    for spec in built["specs_full"]:
        name = spec["function"]["name"]
        body = json.dumps(spec, ensure_ascii=False)
        n = len(tok.encode("\n" + body, add_special_tokens=False).ids)
        print(f"  {name:<22} read_only={name in names_ro!s:<5} {n:>5} tokens")
    print()

    print("== the tool HEAD, the quantity gx10-1 measured ==")
    #: THE SAME STRING ON BOTH BOXES: the templated system message with an
    #: EMPTY system content, so the number is the head and nothing else. The
    #: index of `</tools>` in a real prompt is a different quantity and
    #: comparing the two was half of the 95-token puzzle.
    for label, specs in (("full", built["specs_full"]), ("read-only", built["specs_ro"])):
        head = render(built["template"], [{"role": "system", "content": ""},
                                          {"role": "user", "content": ""}],
                      specs, enable_thinking=False, add_generation_prompt=False)
        n = len(tok.encode(head, add_special_tokens=False).ids)
        print(f"  {label:<10} head {n:>6} tokens ({len(specs)} tool(s))")
    print()

    print("== the prefix ==")
    print(f"seal: {built['reseed']}")
    print(f"block {built['block']} tokens; aligned prefix "
          f"{asm.aligned.tokens_after if asm.aligned else '?'} tokens "
          f"(before padding {asm.aligned.tokens_before if asm.aligned else '?'})")
    if region is not None:
        print(f"history region: {region.turns} turn(s), {region.tokens} tokens, "
              f"{region.blocks} block(s), sealed_blocks {region.sealed_blocks}")
    print()

    print("== the two prompts ==")
    for name in ("voice", "bid"):
        enc = out[name]["enc"]
        print(f"{name:<6} {len(enc.ids):>7} tokens, {len(out[name]['prompt']):>8} chars, "
              f"{len(out[name]['specs'] or ()):>2} tool(s)")
    delta = len(voice["enc"].ids) - len(bid["enc"].ids)
    print(f"the bid is {delta} tokens {'smaller' if delta > 0 else 'larger'} "
          f"(live: 3,600 smaller, results 169 section 1)")
    print()

    idx = first_difference(voice["enc"].ids, bid["enc"].ids)
    print("== THE FIRST DIFFERING TOKEN ==")
    print(f"index {idx} of {len(voice['enc'].ids)} (voice) and "
          f"{len(bid['enc'].ids)} (bid)")

    def around(entry, i, span=12):
        ids = entry["enc"].ids
        lo, hi = max(0, i - span), min(len(ids), i + span)
        return tok.decode(ids[lo:i]), tok.decode(ids[i:hi])

    for name in ("voice", "bid"):
        before, after = around(out[name], idx)
        print(f"  {name:<6} ...{before!r} || {after!r}...")
    print()

    print("== where that index falls ==")
    #: The landmarks, by CHAR offset in the rendered prompt mapped to a token
    #: index through the encoding's own offsets -- never by counting a
    #: reconstruction of the template.
    for name in ("voice", "bid"):
        entry = out[name]
        prompt, enc = entry["prompt"], entry["enc"]
        system_text = entry["messages"][0]["content"]
        content_at = prompt.find(system_text[:200])
        region_text = region.region_text() if region is not None else ""
        marks = [("<tools> opens", prompt.find("<tools>")),
                 ("</tools> closes", prompt.find("</tools>")),
                 ("our system content starts", content_at),
                 ("the sealed history starts",
                  content_at + system_text.find(region_text[:200]) if region_text else -1),
                 #: THE ONE THAT PRICES THE ALIGNMENT: the sealed boundary is
                 #: padded to a whole block COUNTED WITH THE FULL TOOL LIST
                 #: (`Brain.prefix_token_counter` -> `warm_tool_specs`), so a
                 #: prompt whose head is a different length ends that region
                 #: off-grid and cannot reuse the last block even against
                 #: another prompt of its own shape.
                 ("the sealed history ends",
                  content_at + system_text.find(region_text[:200]) + len(region_text)
                  if region_text else -1)]
        print(f"  {name}:")
        for label, char in marks:
            if char < 0:
                print(f"    {label:<28} NOT FOUND")
                continue
            tix = token_index_of_char(enc, char)
            extra = f"   (mod {BLOCK} = {tix % BLOCK})" if label.endswith("ends") else ""
            print(f"    {label:<28} char {char:>8}  token {tix:>7}{extra}")
    print()
    print("== the tail, per prompt (the directive must SURVIVE the fit) ==")
    for name in ("voice", "bid"):
        entry = out[name]
        sysmsg = entry["messages"][0]["content"]
        frame_in = FRAME[:40] in sysmsg
        print(f"  {name:<6} user message {len(entry['messages'][-1]['content']):>6} chars; "
              f"the frame's first 40 chars in the system message: {frame_in}")
    print()
    print("== the system messages themselves ==")
    for name in ("voice", "bid"):
        sysmsg = out[name]["messages"][0]["content"]
        print(f"  {name:<6} system message {len(sysmsg):>8} chars, "
              f"sha-free length only; identical to the other: "
              f"{sysmsg == out['voice' if name == 'bid' else 'bid']['messages'][0]['content']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
