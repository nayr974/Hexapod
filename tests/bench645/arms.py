"""BRIEF 645's bench, step 3: the arms of spec section 10 that need only 645.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

  today   the reply as before 645: no judgement, no lookup, no fold
  early   early lookups only: the judgement and its lookups; a result rides
          the tail or answers the model's own call, and is never folded
  fold    early lookups with the fold (645 as it lands)
  afterthought  (646) early lookups, no fold, and the afterthought check at
          the reply's end; a yes is offered to the copy's agenda, priced, and
          its follow-up written by the words job's own frame (a remark turn on
          the same bench session), then withdrawn
  both    (646) the fold and the afterthought together

Every turn of every population (`dump.py`) is replayed through THIS TREE's
`RunEngine` and `ContextAssembler` on a bench session of its own,
`bench-645-<arm>-<population>-<i>` (never his `reachy`), in a private copy of
the read-only master store (`make_copy.py`), its eight turns before seeded
into that session as its history. The tools are the web family (one cached
route: a query asked twice, in any arm, reaches the search site once, so the
arms see the same results and the bench adds at most one request per query
to the live route) and the memory family over the copy; any other tool the
model calls is answered "not on the bench".

Tier A: gx10-1's live engine, its port and served name from the live argv
(`dump.py` read them), reached by `ssh ryan@192.168.88.1 curl` to
127.0.0.1:<port> (no tunnel, no listener), at priority 2 (nightly), so his
own turns are served first. Tier B: gx10-2's decision service at
`--tier-b-url`, its key read from THIS process's environment variable
`--tier-b-key-env` (run it under a unit whose EnvironmentFile carries it; the
key is never on a command line, never printed).

Per turn, one JSON line: submit to first delta, first sentence, the longest
gap between deltas, the whole reply's time, requests, folds, what the late
row recorded (lookups and their states), searches made against the cache,
the post-fold request's uncached tokens and time to first token, the reply.

BRIEF 660 (1), THE BENCH TELLS THE TRUTH: `--memory as_of` (the default)
replays each turn on its OWN store, built from the dump with only the rows
older than that turn (`make_copy.build_copy(before=<its ts>)`), so a deeper
lookup cannot find what happened after it; `--memory today` is the master
copy every turn shared before 660 (run 3's bench), for the comparison.
`--session-prefix` names the bench sessions (never `reachy`); `--all-kinds`
words an addition or a question as a correction is (decision 260 keeps them
unspoken live; the bench writes them out for his reading), and every
follow-up is recorded as he would hear it through THIS tree's own cut and
drop (`heard_as`).

BRIEF 724, A BENCH SENDS THE PROMPT THE ROBOT SENDS (`live_shape.py`): the
assembler is the brain's own (`brain.app.build_assembler`: the recent lines
as real messages, the directive above his words), the turn's history is the
day's rows with their own ids under the boundary that held (`dump.py`'s
`history`), written row by row (`live_shape.walk_day`), and every row and
printed figure says `rebuilt`: the prompt is not proven to be the request
(`match.py` is that proof, and says how far it goes).

Usage: arms.py DUMP.json MASTER.db OUT.jsonl [--arms today,early,fold]
               [--limit N] [--tier-b-url URL] [--tier-b-key-env NAME] [--dry]
               [--memory as_of|today] [--session-prefix P] [--all-kinds]
--dry: no ssh, no engine, no network: a scripted Tier A, a judgement that
looks up the search population, a synthetic search route.
"""
import argparse
import asyncio
import contextlib
import dataclasses
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import time

import httpx
from brain.context.assembly import ContextAssembler
from brain.context.blocks import approx_tokens
from brain.gateway import GatewayConfig, ModelGateway, TextDelta, TierConfig, UsageDelta
from brain.store import Store
from brain.tools import ToolRegistry, ToolsConfig, build_core_families
from brain.tools import web as web_tool
from brain.turn import RunEngine
from brain.turn import late_context as late_mod
from brain.turn.turns import Turn

try:  #: run as a script (`tests/bench645` on sys.path) or imported as a module
    import live_shape
    from make_copy import build_copy
except ImportError:  # pragma: no cover
    from tests.bench645 import live_shape
    from tests.bench645.make_copy import build_copy

REPO = pathlib.Path(__file__).resolve().parents[2]
ARMS = ("today", "early", "fold", "afterthought", "both")
#: BRIEF 646: the arms that run the afterthought check.
AFTER_ARMS = ("afterthought", "both")
BENCH_PREFIX = "bench-645"
PRIORITY = 2
LANDING_WAIT_S = 20.0


# --------------------------------------------------------------- Tier A by ssh


class _SshBody(httpx.AsyncByteStream):
    def __init__(self, proc, first: bytes) -> None:
        self.proc, self.first = proc, first

    async def __aiter__(self):
        if self.first:
            yield self.first
        while True:
            chunk = await self.proc.stdout.read(4096)
            if not chunk:
                break
            yield chunk

    async def aclose(self) -> None:
        #: Stopped by the PID this harness started, never by pattern; the
        #: remote curl loses its pipe and vLLM drops the disconnected request.
        if self.proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                self.proc.kill()
        with contextlib.suppress(Exception):
            await self.proc.wait()


class SshTierA(httpx.AsyncBaseTransport):
    """Requests to Tier A's loopback URL go through `ssh ryan@192.168.88.1
    curl`; every other request (Tier B, on this box) goes out as usual."""

    def __init__(self, port: str) -> None:
        self.port = str(port)
        self.plain = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != "127.0.0.1" or str(request.url.port) != self.port:
            return await self.plain.handle_async_request(request)
        body = await request.aread()
        remote = (f"curl -sS -N -i -m 240 -H 'Content-Type: application/json' -H 'Expect:' "
                  f"--data-binary @- http://127.0.0.1:{self.port}{request.url.raw_path.decode()}")
        proc = await asyncio.create_subprocess_exec(
            "ssh", "ryan@192.168.88.1", remote, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        proc.stdin.write(body)
        await proc.stdin.drain()
        proc.stdin.close()
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = await proc.stdout.read(4096)
            if not chunk:
                break
            head += chunk
        raw, _, rest = head.partition(b"\r\n\r\n")
        lines = raw.decode(errors="replace").split("\r\n")
        status = int(lines[0].split()[1]) if lines and len(lines[0].split()) > 1 else 502
        headers = [tuple(x.split(": ", 1)) for x in lines[1:] if ": " in x]
        headers = [(k, v) for k, v in headers if k.lower() not in ("content-length",
                                                                   "transfer-encoding")]
        return httpx.Response(status, headers=headers, stream=_SshBody(proc, rest),
                              request=request)


# ------------------------------------------------------------------ the dry run


class DryGateway:
    """Tier A scripted from the dump's own reply, sentence by sentence; Tier B a
    judgement that looks up the search population's turns."""

    def __init__(self) -> None:
        self.replies: dict[str, str] = {}
        self.population = ""
        self.late = None
        self.ledger = []

    def stream_turn(self, req):
        return self._run(req)

    async def _run(self, req):
        session = str((req.tags or {}).get("session") or "")
        reply = self.replies.get(session, "All right.")
        if "A follow-up to what you just said" in json.dumps(req.messages) or \
                "continues that answer" in json.dumps(req.messages):
            #: BRIEF 646: the dry words job's follow-up.
            reply = "Oh, and one more thing."
        for k, part in enumerate(reply.replace(". ", ".\n").splitlines()):
            yield TextDelta(text=part + " ")
            DRY_STREAMING.set()
            if k == 0 and self.late is not None and not req.messages[-1].get("tool_call_id"):
                #: The dry run's lookups land after the first sentence, so the
                #: fold path runs too.
                outs = [x.task for x in self.late.holding.every() if x.task is not None]
                await asyncio.gather(*outs, return_exceptions=True)
        yield UsageDelta(prompt_tokens=100, cached_tokens=80, completion_tokens=20)

    async def complete_json(self, req):
        content = req.messages[-1]["content"]
        if req.schema_name == "afterthought":
            #: BRIEF 646's dry check: an addition when a result is in, else none.
            heard = content.split("The person said:", 1)[-1].split("\n", 1)[0].strip(' "')
            found = content.split("Found for this exchange", 1)[-1]
            line = next((ln.strip("- ") for ln in found.splitlines()[1:]
                         if ln.startswith("- ")), "")
            if line:
                return {"kind": "addition", "gist": line[:120], "agenda_item": False,
                    "tool": "", "bears_on": heard[:80]}
            return {"kind": "none", "gist": "", "agenda_item": False, "tool": "",
                    "bears_on": ""}
        heard = content.rsplit("latest turn:", 1)[-1].strip(' "')
        earlier = [ln.split(":", 1)[1].strip() for ln in content.splitlines()
                   if ln.startswith("- the person:")]
        pop = self.population
        return {"web_query": heard[:60] if pop == "search" else "",
                "memory_query": (earlier[-1] if earlier else heard)[:60]
                if pop == "followup" else ""}

    async def embed(self, texts, **_kwargs):
        return [[1.0] + [0.0] * 383 for _ in texts]

    async def aclose(self) -> None:
        pass


#: The dry route answers only once the reply has begun, so the dry run's
#: lookups land mid-reply and the fold path runs (bounded, on its worker thread).
DRY_STREAMING = threading.Event()


def dry_search(query, *, max_results, timeout_s, route=None, page=1):
    DRY_STREAMING.wait(5.0)
    return [{"title": f"About {query}", "body": f"A synthetic result for {query}.",
             "href": "https://example.invalid/1"}]


# --------------------------------------------------------------------- the run


class CachedRoute:
    """One search route, cached by query across the whole bench. A query asked
    again is answered after the time its first answer took (on the search's
    worker thread), so a later arm's lookup lands when a live one would have
    and is not moved into an earlier window by the cache."""

    def __init__(self, path: pathlib.Path, live, *, dry: bool = False) -> None:
        self.path, self.live, self.dry = path, live, dry
        self.cache = json.loads(path.read_text()) if path.exists() else {}
        self.asked = 0
        self.reached = 0

    def __call__(self, query, *, max_results, timeout_s, route=None, page=1):
        self.asked += 1
        key = f"{route}|{page}|{max_results}|{web_tool.search_key(query)}"
        if key not in self.cache:
            self.reached += 1
            t0 = time.monotonic()
            try:
                got = {"hits": self.live(query, max_results=max_results,
                                         timeout_s=timeout_s, route=route,
                                         **({"page": page} if page > 1 else {}))}
            except web_tool.NoResults:
                got = {"no_results": True}
            except Exception as exc:  # noqa: BLE001 - kept, so every arm sees it
                got = {"error": f"{type(exc).__name__}: {exc}"}
            got["took_s"] = round(time.monotonic() - t0, 3)
            self.cache[key] = got
            self.path.write_text(json.dumps(self.cache))
        else:
            got = self.cache[key]
            if self.dry:
                DRY_STREAMING.wait(5.0)
            else:
                #: A replay of the measured latency, not a pacing wait.
                time.sleep(min(float(got.get("took_s") or 0.0), float(timeout_s)))
        if got.get("no_results"):
            raise web_tool.NoResults(query)
        if "error" in got:
            raise RuntimeError(got["error"])
        return got["hits"]


class SendStamps:
    """Each Tier A request's send instant, per run (the gateway wrapped)."""

    def __init__(self, gateway) -> None:
        self.gateway = gateway
        self.sent: dict[str, list[float]] = {}

    def wrap(self) -> None:
        inner = self.gateway.stream_turn

        def stream_turn(req):
            run_id = str((req.tags or {}).get("run_id") or "")
            self.sent.setdefault(run_id, []).append(time.monotonic())
            return inner(req)

        self.gateway.stream_turn = stream_turn


class EarlyOnly(RunEngine):
    """The `early` arm: the judgement and its lookups, never a fold."""

    def _open_stream(self, run, request):
        return self.gateway.stream_turn(request)


class Stamps:
    def __init__(self) -> None:
        self.t: dict[str, list[tuple[float, str]]] = {}
        self.states: dict[str, str] = {}

    def __call__(self, session_id, frame) -> None:
        now = time.monotonic()
        if frame.get("type") == "assistant_delta":
            self.t.setdefault(frame["run_id"], []).append((now, frame.get("text") or ""))
        elif frame.get("type") == "run_state" and frame.get("state") in (
                "final", "silent", "aborted", "error"):
            self.states[frame["run_id"]] = frame["state"]


def seed(store, session: str, before) -> None:
    """BEFORE 724, AND STILL IMPORTED BY BENCHES THAT ARE NOT THIS ONE: the
    lines with fresh ids 1..n, which a copy carrying the live day boundary
    excludes (717). `one_turn` seeds through `live_shape.seed_turn`."""
    for i, line in enumerate(before):
        store.append("turns", {"session_id": session, "turn_seq": i + 1,
                               "role": line["role"], "text": line["text"],
                               "source": line.get("source") or ("voice"
                                                                if line["role"] == "user"
                                                                else None)},
                     writer="bench.645")


def lookup_window(lookup, deltas, t0) -> dict:
    """Where a lookup's result landed against THIS arm's own reply timings
    (one clock, `time.monotonic`, the LateContext's default): before the
    reply's first delta, while its text was still being written (the fold's
    window), after the text was finished (kept for 646), or never."""
    landed = lookup.landed_at
    if landed is None or not lookup.text:
        where = "never"
    elif not deltas or landed < deltas[0][0]:
        where = "before_text"
    elif landed <= deltas[-1][0]:
        where = "while_written"
    else:
        where = "after_written"
    return {"source": lookup.source, "state": lookup.state, "window": where,
            "landed_ms": None if landed is None else int((landed - t0) * 1000),
            "text_done_ms": int((deltas[-1][0] - t0) * 1000) if deltas else None}


def after_result_sentence(deltas, sent, t0) -> int | None:
    """When the first sentence written after request 2 was sent completed."""
    if len(sent) < 2:
        return None
    from brain.turn.pacing import cut_at_first_sentence

    acc = ""
    for t, text in deltas:
        if t < sent[1]:
            continue
        acc += text
        if cut_at_first_sentence(acc + " ")[0]:
            return int((t - t0) * 1000)
    return None


def first_sentence_at(deltas, t0) -> int | None:
    from brain.turn.pacing import cut_at_first_sentence

    acc = ""
    for t, text in deltas:
        acc += text
        if cut_at_first_sentence(acc + " ")[0]:
            return int((t - t0) * 1000)
    return None


def heard_as(after_mod, text: str, said: str, *, who: str = "", heard: str = "") -> dict:
    """BRIEF 660: the follow-up as he would hear it through THIS tree's own
    cut (`edit_follow_up`, absent before 660) and drop (`drop_reason`)."""
    edit = getattr(after_mod, "edit_follow_up", None)
    out, cuts = edit(text, said) if edit is not None else (text, ())
    try:
        reason = after_mod.drop_reason(out, said, who=who, heard=heard)
    except TypeError:
        reason = after_mod.drop_reason(out, said)
    if edit is not None and str(text or "").strip() and not str(out or "").strip():
        reason = "repeat"
    return {"would_hear": "" if reason else out, "drop": reason, "cuts": list(cuts)}


async def afterthought_of(after, engine, store, stamps, session, *,
                          his_turn_at: float) -> dict | None:
    """BRIEF 646: the check's record for this turn; for a yes, the item's
    price against rung 4's cost, twice: WITH the gate's skip of the his-turn
    damper for an afterthought (`would_speak`, as built) and WITHOUT it
    (`would_speak_damped`: `W_HIS_TURN` faded linearly over
    `HIS_TURN_FADE_S` from his turn's submit to the offer, the gate's own
    arithmetic). The gate's other terms (said, subject, episode, recent act,
    gain, welcome) are the live room's and are not on the bench, so both are
    the item's own value against its rung; and the follow-up written by
    the words job's frame on the same bench session. The item is then
    withdrawn, so the next turn's check starts from the copy's agenda."""
    from brain.social.l4 import directive_for, words_frame
    from brain.social.moment import RUNG_COST
    from brain.social.submit import remark_turn
    from brain.turn import afterthought as after_mod

    from mind import agenda

    await after.drain()
    rec = dict(after.last or {})
    if rec.get("outcome") != after_mod.OFFERED:
        return rec or None
    state = agenda.load(store)
    row = next((r for r in state.get("items") or () if r.get("id") == rec.get("agenda_id")),
               None)
    if row is not None:
        factor = agenda.cooling_factor(state, row, now=after.now())
        rec["value"] = round(float(row.get("value") or 0.0) * factor, 3)
        from brain.social.moment import HIS_TURN_FADE_S, W_HIS_TURN

        cost = RUNG_COST[agenda.RUNG_RAISE]
        rec["would_speak"] = rec["value"] > cost
        since = time.monotonic() - float(his_turn_at)
        damper = W_HIS_TURN * max(0.0, 1.0 - since / HIS_TURN_FADE_S)
        rec["since_his_turn_s"] = round(since, 2)
        rec["his_turn_damper"] = round(damper, 3)
        rec["would_speak_damped"] = rec["value"] - damper > cost
    kind = str(rec.get("kind") or "")
    if row is None:
        return rec
    #: The words call's subject as production builds it: the decider's
    #: candidate for the row, through `moment._want_subject` (his turn, the
    #: reply as spoken, the gist), never a phrase built here.
    from brain.social.moment import _want_subject

    candidate = agenda.to_candidate(row, now=after.now())
    frame = words_frame(subject=_want_subject(candidate), origin=after_mod.ORIGIN, why=kind)
    rec["frame_carries_exchange"] = "You replied, aloud:" in frame
    run_id, _adm = await engine.submit(remark_turn(session_id=session,
                                                   agenda_id=str(rec.get("agenda_id") or ""),
                                                   system_context=frame,
                                                   directive=directive_for(after_mod.ORIGIN)))
    await engine.settle(timeout_s=300.0)
    rec["follow_up"] = "".join(text for _t, text in stamps.t.get(run_id or "", []))
    rec["follow_up_state"] = stamps.states.get(run_id or "")
    heard, said = after_mod.exchange_of(str(rec.get("run_id") or "")) or ("", "")
    rec.update(heard_as(after_mod, rec["follow_up"], said, who="Ryan", heard=heard))
    after.on_onset()
    await after.drain()
    return rec


async def one_arm(arm, dump, master, out, args, cache) -> None:
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"b645-{arm}-", dir=str(out.parent)))
    shared = None
    if args.memory == "today":
        #: Run 3's bench: one copy of today's rows for every turn.
        shared = work / "arm.db"
        shutil.copyfile(master, shared)
        shared.chmod(0o600)
    port = str((dump.get("tier_a") or {}).get("--port") or "")
    model = str((dump.get("tier_a") or {}).get("--served-model-name") or "")
    if args.dry:
        gateway = DryGateway()
    else:
        key = os.environ.get(args.tier_b_key_env, "") if args.tier_b_key_env else ""
        config = GatewayConfig(
            a=TierConfig(base_url=f"http://127.0.0.1:{port}", served_model_name=model),
            b=TierConfig(base_url=args.tier_b_url, served_model_name=args.tier_b_model,
                         api_key=key))
        gateway = ModelGateway(config, transport=SshTierA(port))
    registry = ToolRegistry()
    #: Every session may read memory here: the copy is the bench's own, and
    #: the default allow-list (the robot's sessions) refuses `bench-645-*`,
    #: which is how the first run's memory half came back empty.
    tools_cfg = dataclasses.replace(ToolsConfig.from_env({}), memory_sessions=())
    for family, tools in build_core_families(tools_cfg).items():
        if family == "memory":
            registry.register_family(family, tools)
    registry.register_family("web", web_tool.build(tools_cfg, search=cache,
                                                   pacer=web_tool.PACER))
    stamps = Stamps()
    sends = SendStamps(gateway)
    sends.wrap()
    rows = []
    for population, items in dump["populations"].items():
        if args.populations and population not in args.populations.split(","):
            continue
        for i, item in enumerate(items[: args.limit or None]):
            session = f"{args.session_prefix}-{arm}-{population}-{i}"
            assert session != "reachy" and session.startswith("bench-")
            if shared is not None:
                db, copied = shared, {"before": None}
            else:
                #: BRIEF 660 (1): this turn's own store, rows older than it.
                db = work / f"turn-{population}-{i}.db"
                copied = build_copy(dump, db, before=str(item.get("ts") or ""))
            with Store.open(db) as store:
                row = await one_turn(arm, store, gateway, registry, stamps, sends, cache,
                                     args, session, population, i, item)
            row["memory_copy"] = copied
            rows.append(row)
            if shared is None:
                for leftover in work.glob(f"turn-{population}-{i}.db*"):
                    leftover.unlink()
    await gateway.aclose()
    with open(out, "a") as fh:
        for row in rows:
            fh.write(json.dumps(row, default=str) + "\n")
    shutil.rmtree(work)


async def one_turn(arm, store, gateway, registry, stamps, sends, cache, args, session,
                   population, i, item) -> dict:
    """One replayed turn on its own engine over `store`."""
    from brain.context.recall import recall_for_turn

    #: BRIEF 724: the brain's own construction (582's shape, 583's tail),
    #: through this module's `ContextAssembler` so a bench's subclass still
    #: takes (709's `ArmAssembler`, 701, 708).
    asm = live_shape.live_assembler(store, cls=ContextAssembler, count_tokens=approx_tokens)
    asm.align(approx_tokens)
    #: BRIEF 724 (a): the day's rows with their own ids and the day's boundary,
    #: written row by row as the brain read them.
    turns, seeded = live_shape.seed_turn(store.path, item, session=session)
    live_shape.walk_day(store.path, asm, session=session, turns=turns)
    cls = EarlyOnly if arm in ("early", "afterthought") else RunEngine
    engine = cls(store=store, gateway=gateway, assembler=asm, broadcast=stamps,
                 tools=registry, recall=recall_for_turn, priority=PRIORITY,
                 merge_window_s=0.0)
    late = late_mod.LateContext(gateway) if arm != "today" else None
    engine.late_context = late
    if args.dry:
        gateway.late = late
    after = None
    if arm in AFTER_ARMS:
        from brain.turn import afterthought as after_mod

        if args.all_kinds:
            #: The bench words every kind (decision 260 keeps additions and
            #: questions unspoken live; his reading needs them written out).
            after_mod.LIVE_KINDS = frozenset(k for k in after_mod.KINDS
                                             if k != after_mod.NONE)
        #: The bench has no room, no rest and no social layer: somebody is
        #: in view, awake, in an open conversation, the reply's audio over.
        after = after_mod.Afterthought(
            store, gateway, late, hold=lambda: None, resting=lambda: False,
            in_view=lambda _wall: True, in_conversation=lambda: True)
        engine.afterthought = after
        engine.exchange_done = after.exchange
        after.session_id = session
    if args.dry:
        gateway.replies[session] = item.get("reply") or "All right."
        gateway.population = population
    ledger_mark = len(getattr(gateway, "ledger", ()) or ())
    DRY_STREAMING.clear()
    asked0, reached0 = cache.asked, cache.reached
    t0 = time.monotonic()
    run_id, _adm = await engine.submit(Turn(text=item["text"], session_id=session,
                                            via="voice", speaker="Ryan"))
    await engine.settle(timeout_s=300.0)
    t_end = time.monotonic()
    follow = await afterthought_of(after, engine, store, stamps, session,
                                   his_turn_at=t0) \
        if after is not None else None
    windows = []
    if late is not None:
        #: Nothing of this turn may still be out when the next starts.
        outs = [x.task for x in late.holding.every() if x.task is not None]
        with contextlib.suppress(Exception):
            await asyncio.wait_for(asyncio.gather(*outs, return_exceptions=True),
                                   LANDING_WAIT_S)
        late.on_onset()
    deltas = stamps.t.get(run_id or "", [])
    if late is not None:
        windows = [lookup_window(x, deltas, t0)
                   for x in late.holding.of_run(run_id or "")]
    gaps = [int((b[0] - a[0]) * 1000) for a, b in zip(deltas, deltas[1:], strict=False)]
    calls = [r for r in list(getattr(gateway, "ledger", ()) or ())[ledger_mark:]
             if run_id in ((r.get("tags") or {}).get("run_id"),
                           (r.get("tags") or {}).get("for_run"))]
    late_row = next((r["json"] for r in store.query(
        "ledger", where={"source": "gateway"}, order="id desc", limit=50)
        if isinstance(r["json"], dict) and r["json"].get("run_id") == run_id
        and r["json"].get("event") == late_mod.LEDGER_EVENT), None)
    reply = "".join(text for _t, text in deltas)
    post = [c for c in calls if c.get("method") == "stream_turn"][1:]
    row = {
        #: BRIEF 724 (c): this prompt was rebuilt, never matched to the
        #: request (`match.py` is the proof of the shape; no figure here is
        #: the request's own).
        "prompt": live_shape.REBUILT,
        "history_seeded": seeded,
        "arm": arm, "population": population, "i": i, "turn_id": item["id"],
        "turn_ts": item.get("ts"),
        "text": item["text"], "reply": reply, "reply_then": item.get("reply"),
        "state": stamps.states.get(run_id or ""),
        "first_delta_ms": int((deltas[0][0] - t0) * 1000) if deltas else None,
        "first_sentence_ms": first_sentence_at(deltas, t0),
        "max_gap_ms": max(gaps) if gaps else 0,
        "reply_ms": int((t_end - t0) * 1000),
        "requests": len([c for c in calls if c.get("method") == "stream_turn"]),
        "tier_b_calls": len([c for c in calls if c.get("tier") == "b"]),
        "post_requests": [{"prompt": c.get("prompt_tokens"),
                           "cached": c.get("cached_tokens"),
                           "ttft_ms": c.get("ttft_ms")} for c in post],
        "searches_asked": cache.asked - asked0,
        "searches_reached_site": cache.reached - reached0,
        "late": late_row,
        "lookup_windows": windows,
        #: The first sentence completed by text written after the
        #: first request that carried a result (a tool's or a
        #: fold's): the earliest sentence that CAN carry the fact.
        "result_sentence_ms": after_result_sentence(
            deltas, sends.sent.get(run_id or "", []), t0),
        "request_sent_ms": [int((t - t0) * 1000)
                            for t in sends.sent.get(run_id or "", [])],
        #: BRIEF 646: the check's verdict, the decider's price and
        #: the follow-up as the words job wrote it.
        "afterthought": follow,
        #: BRIEF 660: the held memory results' text, for the provenance read.
        "held": [{"source": x.source, "state": x.state, "text": (x.text or "")[:600]}
                 for x in (late.holding.of_run(run_id or "") if late is not None else ())],
    }
    print(arm, population, i, row["first_delta_ms"],
          (late_row or {}).get("folds"), repr(reply[:80]), f"[{live_shape.REBUILT}]",
          flush=True)
    await engine.aclose()
    return row


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("master")
    ap.add_argument("out")
    #: `fold` before `early`: the arm that lands live reaches the site first.
    ap.add_argument("--arms", default="today,fold,early")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--populations", default="", help="comma list; all when empty")
    ap.add_argument("--tier-b-url", default="http://192.168.88.3:8004")
    ap.add_argument("--tier-b-model", default="tier-b")
    ap.add_argument("--tier-b-key-env", default="")
    ap.add_argument("--dry", action="store_true")
    #: BRIEF 660 (1).
    ap.add_argument("--memory", choices=("as_of", "today"), default="as_of")
    ap.add_argument("--session-prefix", default=BENCH_PREFIX)
    ap.add_argument("--all-kinds", action="store_true")
    args = ap.parse_args()
    dump = json.load(open(args.dump))
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not args.dry and not str((dump.get("tier_a") or {}).get("--port") or "").isdigit():
        sys.exit("no Tier A port in the dump: dump.py reads it from the live argv")
    live = dry_search if args.dry else web_tool._route_search
    cache = CachedRoute(out.with_suffix(".search-cache.json"), live, dry=args.dry)
    for arm in args.arms.split(","):
        if arm not in ARMS:
            sys.exit(f"unknown arm {arm!r}")
        await one_arm(arm, dump, args.master, out, args, cache)
    print("searches asked", cache.asked, "reached the site", cache.reached,
          f"[{live_shape.REBUILT}]")


if __name__ == "__main__":
    asyncio.run(main())
