"""BRIEF 582: `tools/bench_582.py` runs end to end against a stand-in engine.

The bench is run on gx10-1 by another session against the live engine, so it
must not first meet its own bugs there. An `httpx.MockTransport` plays the
engine (`/v1/models`, `/metrics`, `/tokenize`, `/detokenize`, a streamed
`/v1/chat/completions` that calls a search tool when asked to look something
up), and the test reads back what the bench wrote: both shapes, the cut and
promise counts, the stubbed tool call, and a live window read `mode=ro` from a
store it seeded under tmp_path. No socket is opened.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sqlite3

import httpx
import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]


def load_bench():
    spec = importlib.util.spec_from_file_location("bench_582", REPO / "tools" / "bench_582.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sse(chunks):
    body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})


class FakeEngine:
    def __init__(self) -> None:
        self.queries = 0
        self.hits = 0
        self.chats: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "bench-model"}]})
        if path == "/metrics":
            return httpx.Response(200, text=(
                f'vllm:prefix_cache_queries_total{{model_name="m"}} {self.queries}\n'
                f'vllm:prefix_cache_hits_total{{model_name="m"}} {self.hits}\n'))
        body = json.loads(request.content or b"{}")
        if path == "/tokenize":
            n = max(1, len(json.dumps(body.get("messages") or body.get("prompt")).split()))
            return httpx.Response(200, json={"count": n, "tokens": list(range(n))})
        if path == "/detokenize":
            return httpx.Response(200, json={"prompt": f"<{len(body['tokens'])} tokens>"})
        if path == "/v1/chat/completions":
            return self.chat(body)
        return httpx.Response(404)

    def chat(self, body: dict) -> httpx.Response:
        self.chats.append(body)
        n = len(json.dumps(body["messages"]).split())
        self.queries += n
        self.hits += max(0, n - 40)
        last = body["messages"][-1]
        asked = next((m for m in reversed(body["messages"]) if m["role"] == "user"), last)
        usage = {"prompt_tokens": n, "completion_tokens": 9,
                 "prompt_tokens_details": {"cached_tokens": max(0, n - 40)}}
        #: Like the live model on the hold path: the clause first, the call on
        #: the continuation (request 1 is aborted at the clause).
        wants_tool = (last["role"] in ("user", "assistant") and any(
            w in asked["content"].lower() for w in ("search", "look up")))
        if wants_tool and body.get("tools") and last["role"] == "user":
            return sse([{"choices": [{"delta": {"content": "Searching. "}}]},
                        {"choices": [{"delta": {}, "finish_reason": "stop"}]},
                        {"choices": [], "usage": usage}])
        if wants_tool and body.get("tools"):
            return sse([
                        {"choices": [{"delta": {"tool_calls": [{
                            "index": 0, "id": "c1", "function": {
                                "name": "web_search", "arguments": '{"query": "x"}'}}]},
                            "finish_reason": "tool_calls"}]},
                        {"choices": [], "usage": usage}])
        if last["role"] == "user" and last["content"].endswith("Ryan: Okay."):
            #: A wordless act: stage tags and nothing said (583's two "cuts").
            return sse([{"choices": [{"delta": {"content": "[EMOTION:happy] [LOOK:ryan]"},
                                      "finish_reason": "stop"}]},
                        {"choices": [], "usage": usage}])
        if body.get("continue_final_message"):
            words = ["and", "that", "is", "the", "whole", "answer", "for", "now."]
        elif last["role"] == "tool":
            words = ["It", "will", "rain", "tomorrow."]
        else:
            words = ["Sure,", "here", "is", "a", "bench", "reply,", "with", "more", "after."]
        chunks = [{"choices": [{"delta": {"content": w + " "}}]} for w in words]
        chunks.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        chunks.append({"choices": [], "usage": usage})
        return sse(chunks)


def live_store(path: pathlib.Path) -> pathlib.Path:
    """A store shaped like the live one, with a cut-looking reply in the window."""
    from brain.store import Store

    with Store.open(path) as store:
        rows = [("user", "presence", "Ryan just arrived", "rp"),
                ("assistant", None, "[EMOTION:happy] Back again. [LOOK:ryan]", "rp"),
                ("user", "voice", "Yes, robot.", "r1"),
                ("assistant", None, "Yes to", "r1")]
        for role, source, text, run in rows:
            value = {"session_id": "reachy", "role": role, "text": text, "run_id": run}
            if source:
                value["source"] = source
            store.append("turns", value, writer="test")
    return path


def test_the_bench_runs_both_shapes_end_to_end(tmp_path, monkeypatch, capsys):
    bench = load_bench()
    fake = FakeEngine()
    real_client = httpx.Client

    def client(*args, **kwargs):
        kwargs.pop("verify", None)
        return real_client(*args, transport=httpx.MockTransport(fake.handler), **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    db = live_store(tmp_path / "live.db")
    out = tmp_path / "out"
    code = bench.main(["--engine", "http://engine.invalid:18300", "--out", str(out),
                       "--runs", "3", "--live-db", str(db),
                       "--window", "2000-01-01T00:00:00", "2999-01-01T00:00:00",
                       "--render-shapes", "baseline,577,new",
                       "--shapes", "baseline,new,583"])
    assert code == 0
    rows = [json.loads(line) for line in (out / "turns.jsonl").read_text().splitlines()]
    shapes = {r["shape"] for r in rows}
    assert shapes == {"baseline", "new", "583"}
    per_shape = sum(1 for step in bench.SCRIPT[0] + bench.SCRIPT[1] + bench.SCRIPT[2]
                    if step[0] != "robot")
    assert sum(1 for r in rows if r["shape"] == "new" and not r.get("replay")) == per_shape
    assert all(r["session"] if "session" in r else True for r in rows)
    searched = [r for r in rows if r["tool_calls"]]
    assert searched and all(c["name"] == "web_search" for r in searched
                            for c in r["tool_calls"])
    assert all(not r["cut"] for r in rows), "a wordless act was counted as a cut"
    assert any(r["wordless"] for r in rows), "the tags-only reply was not seen as wordless"
    new = [r for r in rows if r["shape"] == "new"]
    assert any(r["roles"][1:3] == ["user", "assistant"] for r in new), (
        "the new shape sent no conversation messages")
    assert all(r["roles"] == ["system", "user"] for r in rows if r["shape"] == "baseline")
    warms = [p for r in rows if not r.get("replay") for p in r["warm"]["passes"]]
    assert warms and all(len(r["warm"]["passes"]) <= 3 for r in rows if not r.get("replay"))
    for body in fake.chats:
        assert body["priority"] == 1
    summary = json.loads((out / "summary.json").read_text())
    assert [s["shape"] for s in summary["shapes"]] == [
        "baseline", "new", "583", "baseline (live replay)", "new (live replay)",
        "583 (live replay)"]
    replayed = [r for r in rows if r.get("replay")]
    assert {r["shape"] for r in replayed} == {"baseline", "new", "583"}
    padded = [r["warm"].get("pad") for r in rows if r["shape"] == "583" and not r.get("replay")]
    assert padded and all(p is not None for p in padded), "the 583 shape never padded"
    assert all(r["live_reply"] == "Yes to" for r in replayed), "the live reply was not kept"
    index = [json.loads(x) for x in (out / "render" / "index.jsonl").read_text().splitlines()]
    assert {e["shape"] for e in index} >= {"baseline", "577", "new"}
    assert any(e["reply_cut_like"] for e in index)
    assert list((out / "render").glob("new-turn*.prompt.txt"))
    printed = capsys.readouterr().out
    assert "== baseline" in printed and "== new" in printed


def test_the_live_store_is_read_through_a_read_only_uri(tmp_path):
    bench = load_bench()
    db = live_store(tmp_path / "live.db")
    got = bench.read_live_window(db, ("2000-01-01T00:00:00", "2999-01-01T00:00:00"))
    assert [t["text"] for t in got["turns"]][-1] == "Yes to"
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("insert into turns (ts, writer, session_id, role) values ('x','x','x','user')")
    conn.close()


def test_the_bench_never_names_a_live_session():
    bench = load_bench()
    assert bench.SESSION == "bench-582" and bench.SESSION not in bench.LIVE_SESSIONS
    source = (REPO / "tools" / "bench_582.py").read_text()
    assert "\"session_id\": SESSION" in source
    assert "'reachy'" in source.split("def read_live_window")[1].split("def render_prompt")[0]
    assert source.count("'reachy'") == 1, "reachy appears outside the read-only window read"
