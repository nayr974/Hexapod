"""One `ledger` row per tool call, written at the registry's one run site (221).

**WHY IT EXISTS: A QUESTION ABOUT THE ROBOT THAT THE STORE COULD NOT ANSWER.**
Six Roon tools were offered to Ryan on 2026-10-17 and two of them could never
have worked -- `roon_search` called a method the installed `roonapi` does not
define, and `roon_play` handed `play_media` a two-word list where it wants a
browse path. Both failures went through `_refusal`, which is the DESIGNED
behaviour: a Roon outage must cost a refusal and never the turn. So nothing
raised, nothing logged above INFO, and no row in the store named the tool. That
is CLAUDE.md's fail-open family -- a degradation whose only symptom is an
absence -- and the five instances already recorded there all end the same way:
the path writes a row or a counter a census can read.

The row is deliberately NOT built on `ToolResult.ok`, which means only "the
executor did not raise". `_refusal` returns a well-formed `{"ok": false}` BODY
with a clean exit, so a row keyed on the registry's own success flag would have
recorded a month of impossible calls as fine -- the instrument agreeing with the
defect it exists to find.
"""

from __future__ import annotations

import pytest
from brain.tools.registry import Tool, ToolContext, ToolRegistry

from brain import row_keys as rk


class Store:
    """**A DOUBLE CARRYING THE PRODUCTION SIGNATURE, AND IT DID NOT.**

    256 step 3a. This was `def append(self, table, row)` -- two positional
    parameters -- against a `brain.store.Store.append` whose third is
    `*, writer: str`, keyword-only and REQUIRED. The registry's call passed
    no `writer=`, so in production it raised `TypeError` on every tool call
    ever made and the registry's own handler swallowed it; `tool_call` rows
    read 0 of 0, every source, all time, across eleven tools.

    Every arm below passed throughout, including the `TOOL_CALL_WRITES`
    key-set assertion, because they ran against a store the production store
    is not. That is results 221's own "the stub one level too high", repeated
    one level down inside the test file 221 added to cure it -- and this file
    is the one that says the cure for an absence is "a row or a counter a
    census can read".

    **THIS CLASS IS NOW THE REVERSE-APPLY.** Restore the old two-positional
    signature and the arms below fail exactly as production failed, with no
    row written. The signature is additionally pinned equal to the real
    store's below, so the double cannot drift away again -- the drift WAS the
    defect, and a double corrected by hand once is a double that rots twice.
    """

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.writers: list[str] = []

    def append(self, table, value, *, writer: str):
        assert table == "ledger"
        assert writer, "the production signature requires a writer"
        self.writers.append(writer)
        self.rows.append(value)
        return len(self.rows)

    def tool_calls(self):
        return [r["json"] for r in self.rows
                if r["json"].get("event") == rk.TOOL_CALL_EVENT]


def tool(name="roon_search", *, family="roon", read_only=True, fn=None,
         timeout_s=5.0, takes=("query", "zone")):
    """A stub `roon_search`. **`takes` IS NOT DECORATION (320).**

    The schema is CLOSED, as every real tool's is, and since 320
    `ToolRegistry.execute` enforces that -- so a stub declaring no properties
    and then handed `{"query": "x", "zone": "Kitchen"}` is refused before its
    executor runs, and the row this file is about would be a refusal's. The
    default names the two fields the real `roon_search` requires, which is
    what the arms here send.
    """
    async def ok(args, ctx):
        del args, ctx
        return {"ok": True}

    return Tool(name=name, description="d",
                parameters={"type": "object",
                            "properties": {f: {"type": "string"} for f in takes},
                            "additionalProperties": False},
                executor=fn or ok, timeout_s=timeout_s, family=family,
                read_only=read_only)


async def run(reg, name, args_json='{}', **ctx_kw):
    return await reg.execute(
        name, args_json,
        context=ToolContext(store=ctx_kw.pop("store", None), **ctx_kw))


@pytest.mark.asyncio
async def test_A_CALL_THAT_WORKED_WRITES_ONE_ROW_WITH_ITS_FAMILY_AND_MS():
    store = Store()
    reg = ToolRegistry([tool()])
    await run(reg, "roon_search", '{"query": "x", "zone": "Kitchen"}',
              store=store, run_id="r1", session_id="reachy")
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_NAME] == "roon_search"
    assert row[rk.TOOL_CALL_FAMILY] == "roon"
    assert row[rk.TOOL_CALL_OK] is True
    assert row[rk.TOOL_CALL_ERROR_CLASS] == ""
    assert row[rk.TOOL_CALL_RUN_ID] == "r1" and row["session_id"] == "reachy"
    assert isinstance(row[rk.TOOL_CALL_MS], int)
    assert set(row) == rk.TOOL_CALL_WRITES, (
        "the writer and its declaration drifted", sorted(set(row) ^ rk.TOOL_CALL_WRITES))


@pytest.mark.asyncio
async def test_THE_ROW_SAYS_WHETHER_THE_EXECUTOR_HAD_TO_READ_ITS_SERVICE_TWICE():
    """**287: `ms` AND `ok` CANNOT ANSWER THIS AND IT IS THE QUESTION.**

    `roonapi` 0.1.6 abandons a browse at 2.5 s, and 287 re-issues it once. A
    call that answered only on the second reading looks exactly like a slow
    call that answered on the first: same `ok`, a `ms` the retry explains and
    nothing says so. This row is the census surface for "how often the
    ceiling is being approached" -- countable BEFORE it is reached, which is
    the whole reason a retry is worth watching.

    Three arms, because a flag that is always one value counts nothing: set,
    unset, and a tool that answered something that is not a boolean.
    """
    async def retried(args, ctx):
        del args, ctx
        return {"ok": True, rk.TOOL_CALL_BROWSE_RETRIED: True}

    async def fibbed(args, ctx):
        del args, ctx
        #: A TRUTHY VALUE OF ANOTHER TYPE IS NOT THE FLAG. `is True` and not
        #: truth, or a count arriving under this name would be recorded as a
        #: retry that may not have happened.
        return {"ok": True, rk.TOOL_CALL_BROWSE_RETRIED: "yes"}

    rows = []
    for name, fn in (("plain", None), ("retried", retried), ("fibbed", fibbed)):
        store = Store()
        reg = ToolRegistry([tool(name=name, fn=fn)])
        await run(reg, name, "{}", store=store)
        (row,) = store.tool_calls()
        rows.append(row[rk.TOOL_CALL_BROWSE_RETRIED])

    assert rows == [False, True, False], rows
    assert all(isinstance(v, bool) for v in rows)


@pytest.mark.asyncio
async def test_THE_ARGUMENT_KEYS_TRAVEL_AND_THE_VALUES_NEVER_DO():
    """**HIS WORDS ARE NOT A SERVICE RECORD.** A search query is what Ryan
    asked for; the ledger carries the SHAPE of the call. Same rule as the TTS
    timing lines carrying chars and not content.
    """
    store = Store()
    reg = ToolRegistry([tool()])
    await run(reg, "roon_search",
              '{"query": "that song about the kitchen tap", "zone": "Office"}',
              store=store)
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_ARG_KEYS] == ["query", "zone"]
    blob = repr(row)
    assert "kitchen tap" not in blob and "Office" not in blob, blob


@pytest.mark.asyncio
async def test_A_REFUSAL_BODY_IS_NOT_A_SUCCESS_AND_CARRIES_THE_EXCEPTION_CLASS():
    """**THE ROON DEFECT, AS THIS ROW WOULD HAVE RECORDED IT ON ITS FIRST CALL.**

    The executor returns cleanly with `{"ok": false, "error": "AttributeError:
    ..."}` -- which is what `_refusal` does and what the registry sees as a
    success. The row reads the body.
    """
    async def refuses(args, ctx):
        del args, ctx
        return {"ok": False,
                "error": "AttributeError: 'RoonApi' object has no attribute "
                         "'search_media'"}

    store = Store()
    reg = ToolRegistry([tool(fn=refuses)])
    res = await run(reg, "roon_search", store=store)
    assert res.ok, "the registry's own flag says success; that is the point"
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_OK] is False
    assert row[rk.TOOL_CALL_ERROR_CLASS] == "AttributeError"
    #: AND NOT THE MESSAGE, which here names an attribute and could as easily
    #: name a path or a query.
    assert "search_media" not in repr(row), repr(row)


@pytest.mark.asyncio
async def test_A_REFUSAL_WITH_PROSE_GETS_Refused_AND_NOT_ITS_FIRST_WORD():
    """A free-text refusal must not smuggle its first word in as a class name,
    or a census groups by whatever the wording happens to start with."""
    async def refuses(args, ctx):
        del args, ctx
        return {"ok": False, "error": "no zone named 'Attic'"}

    store = Store()
    reg = ToolRegistry([tool(fn=refuses)])
    await run(reg, "roon_search", store=store)
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_OK] is False
    assert row[rk.TOOL_CALL_ERROR_CLASS] == "Refused"
    assert "Attic" not in repr(row)


@pytest.mark.asyncio
async def test_A_RAISING_TOOL_CARRIES_ITS_CLASS():
    async def boom(args, ctx):
        del args, ctx
        raise ValueError("a message with a /home/ryan path in it")

    store = Store()
    reg = ToolRegistry([tool(fn=boom)])
    await run(reg, "roon_search", store=store)
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_OK] is False
    assert row[rk.TOOL_CALL_ERROR_CLASS] == "ValueError"
    assert "/home/" not in repr(row)


@pytest.mark.asyncio
async def test_A_TIMEOUT_IS_RECORDED_AS_ONE():
    import asyncio

    async def slow(args, ctx):
        del args, ctx
        await asyncio.sleep(5)

    store = Store()
    reg = ToolRegistry([tool(fn=slow, timeout_s=0.01)])
    await run(reg, "roon_search", store=store)
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_OK] is False
    assert row[rk.TOOL_CALL_ERROR_CLASS] == "Timeout"


@pytest.mark.asyncio
async def test_A_READ_ONLY_REFUSAL_IS_IN_THE_POPULATION():
    """It named a real tool and did not run. Leaving it out would make "tool
    calls" mean two populations one line apart."""
    store = Store()
    reg = ToolRegistry([tool(name="roon_play", read_only=False)])
    await run(reg, "roon_play", store=store, read_only=True)
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_NAME] == "roon_play" and row[rk.TOOL_CALL_OK] is False


@pytest.mark.asyncio
async def test_A_NAME_NO_TOOL_ANSWERS_TO_WRITES_NOTHING():
    """There is no family to file it under and no call was made; a row here
    would count the model's spelling mistakes as tool failures."""
    store = Store()
    reg = ToolRegistry([tool()])
    await run(reg, "roon_serch", store=store)
    assert store.tool_calls() == []


@pytest.mark.asyncio
async def test_NO_STORE_IS_NOT_A_CRASH_AND_A_BROKEN_STORE_COSTS_THE_ROW_ONLY():
    """`store=None` is a real construction, and an instrument that can cost a
    turn is worse than no instrument."""
    class Angry:
        def append(self, *a, **k):
            raise RuntimeError("the store is down")

    reg = ToolRegistry([tool()])
    assert (await run(reg, "roon_search", store=None)).ok
    assert (await run(reg, "roon_search", store=Angry())).ok


@pytest.mark.asyncio
async def test_ONE_ROW_PER_CALL_AND_NOT_ONE_PER_RUN():
    """The `tool_loop` row is per RUN and cannot say which tool. This is the
    gap 221 exists to close, so the counts are asserted apart."""
    store = Store()
    reg = ToolRegistry([tool(), tool(name="roon_zones")])
    await run(reg, "roon_search", store=store)
    await run(reg, "roon_zones", store=store)
    await run(reg, "roon_search", store=store)
    assert [r[rk.TOOL_CALL_NAME] for r in store.tool_calls()] == [
        "roon_search", "roon_zones", "roon_search"]


@pytest.mark.asyncio
async def test_OUR_OWN_REFUSAL_REASON_TRAVELS_AS_A_SLUG():
    """`error_class` says what the library did; `reason` says what WE refused
    and why. The difference between "the core is unhappy" and "the model called
    it wrong" is the difference between two fixes."""
    async def refuses(args, ctx):
        del args, ctx
        return {"ok": False, "reason": "stale_key",
                "error": "LookupError: 'search:1:k1' is from an earlier search"}

    store = Store()
    reg = ToolRegistry([tool(name="roon_play", fn=refuses)])
    await run(reg, "roon_play", store=store)
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_REASON] == "stale_key"
    assert row[rk.TOOL_CALL_ERROR_CLASS] == "LookupError"


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [
    "no zone named 'Attic'",            # a sentence, carrying a zone name
    "Stale Key",                        # spaces and capitals
    "x" * 41,                           # longer than the bound
    "", 7, None, {"a": 1},
])
async def test_A_REASON_THAT_IS_NOT_A_SLUG_CONTRIBUTES_NOTHING(bad):
    """**IT DROPS RATHER THAN RECORDS.** This key is where a sentence would ride
    into a service record, and a sentence is where a zone name, a path or a
    search query rides. The bound is the whole guard, so it is driven with the
    shapes that would defeat a looser one."""
    async def refuses(args, ctx):
        del args, ctx
        return {"ok": False, "reason": bad, "error": "something"}

    store = Store()
    reg = ToolRegistry([tool(fn=refuses)])
    await run(reg, "roon_search", store=store)
    (row,) = store.tool_calls()
    assert row[rk.TOOL_CALL_REASON] == ""
    assert "Attic" not in repr(row)


@pytest.mark.asyncio
async def test_THE_ROON_TOOLS_REFUSALS_ARRIVE_AS_DECLARED_SLUGS_END_TO_END():
    """The adapter, the tool and the row driven together, because each half was
    green on its own while the pair did not work -- which is this whole task."""
    from brain.integrations import roon

    store = Store()
    reg = ToolRegistry([tool(name="roon_play", read_only=False)])
    # the slug set is closed, and the row's guard accepts every member of it
    for slug in sorted(roon.REFUSAL_REASONS):
        async def refuses(args, ctx, _s=slug):
            del args, ctx
            return {"ok": False, "reason": _s, "error": "RuntimeError: x"}

        reg._tools["roon_play"] = tool(name="roon_play", fn=refuses,
                                       read_only=False)
        await run(reg, "roon_play", store=store)
    assert [r[rk.TOOL_CALL_REASON] for r in store.tool_calls()] == sorted(
        roon.REFUSAL_REASONS)


# --------------------------------------------------------------------------
# 256 step 3a: the double must BE the production signature
# --------------------------------------------------------------------------


def test_THE_DOUBLE_HAS_THE_REAL_STORES_APPEND_SIGNATURE():
    """**THE PIN THAT WOULD HAVE CAUGHT IT, AND IT IS ONE LINE OF MEANING.**

    A test double is only evidence about production if it can fail the way
    production fails. This one could not: its `append` took two positional
    arguments where the real one takes two and then a required keyword-only
    `writer`, so the registry's writer-less call was well-formed against the
    double and a `TypeError` against the store. Nineteen green arms, an
    instrument dead since it shipped.

    Compared as the CALLING CONVENTION -- each parameter's name, kind and
    whether it is required -- and deliberately NOT as `inspect.signature`
    equality, which also compares annotations. The first version of this pin
    did compare whole signatures and went red on nothing worse than the
    double omitting `: dict`, which would have taught the next reader to
    copy type hints into a stub to keep a test quiet. What makes a double
    evidence is that it can be CALLED exactly as the real thing; the
    annotations are not that question, and a pin whose subject is wider than
    its name is the fault this whole evening has been about.
    """
    import inspect

    from brain.store.store import Store as RealStore

    def convention(fn):
        return [(p.name, p.kind, p.default is inspect.Parameter.empty)
                for p in inspect.signature(fn).parameters.values()]

    assert convention(Store.append) == convention(RealStore.append), (
        "the double's append must be callable exactly as the production "
        "store's, or every arm in this file is evidence about a store that "
        "does not exist")


@pytest.mark.asyncio
async def test_THE_ROW_CARRIES_A_WRITER_AND_THE_CALL_SURVIVES_IT():
    """The fix itself: the call names its writer and the row lands.

    On the pre-fix code this fails at the `append` above -- no `writer=`
    against a keyword-only required parameter -- and the registry's handler
    turns that into the absence the whole file exists to prevent.
    """
    store = Store()
    reg = ToolRegistry([tool()])

    await run(reg, "roon_search", '{"query": "x"}',
              store=store, run_id="r1", session_id="reachy")

    assert store.writers == ["brain.tools.registry"], \
        "the writer is the module that decided, as every other call site spells it"
    assert len(store.tool_calls()) == 1
