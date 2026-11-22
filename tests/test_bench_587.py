"""BRIEF 587: `tools/bench_587.py` speaks the bench's replies through a stand-in TTS.

The bench is run on gx10-1 by another session against the live engine and the
live TTS service, so it must not first meet its own bugs there. 582's
`FakeEngine` plays the model, an `httpx.MockTransport` plays the TTS service
(`POST /v1/audio/speech`, PCM back), and the test reads back what the bench
wrote: clauses cut and spoken in order with the stage tags stripped, a barged
turn speaking only its first clause, the cap honoured, the key never printed,
and the bench's own session. No socket is opened and no audio is played.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

import httpx

REPO = pathlib.Path(__file__).resolve().parents[1]


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_bench_speaks_each_reply_through_the_tts(tmp_path, monkeypatch, capsys):
    fake = load("test_bench_582_fake", REPO / "tests" / "test_bench_582.py").FakeEngine()
    live_store = load("test_bench_582_store", REPO / "tests" / "test_bench_582.py").live_store
    spoken: list[dict] = []

    def tts(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/audio/speech"
        body = json.loads(request.content)
        spoken.append({**body, "auth": request.headers.get("authorization")})
        return httpx.Response(200, content=b"\0\0" * 4800 * max(1, len(body["input"]) // 10))

    real_client, real_async = httpx.Client, httpx.AsyncClient

    def client(*args, **kwargs):
        return real_client(*args, transport=httpx.MockTransport(fake.handler), **kwargs)

    def async_client(*args, **kwargs):
        return real_async(*args, transport=httpx.MockTransport(tts), **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    monkeypatch.setattr(httpx, "AsyncClient", async_client)
    env = tmp_path / "brain.env"
    env.write_text("BRAIN_VOICE_TTS_URL=http://tts.invalid:8013\n"
                   "BRAIN_VOICE_TTS_KEY=sekrit-value\n"
                   "BRAIN_DECODE_PACING=first_clause_hold\n"
                   "BRAIN_FIRST_CLAUSE_MIN_S=1.0\n"
                   "BRAIN_VOICE_TTS_FIRST_CUT_CHARS=120\n")
    db = live_store(tmp_path / "live.db")
    out = tmp_path / "out"
    monkeypatch.delitem(sys.modules, "bench_582", raising=False)
    bench = load("bench_587", REPO / "tools" / "bench_587.py")
    code = bench.main(["--engine", "http://engine.invalid:18300", "--out", str(out),
                       "--runs", "4", "--no-render", "--shapes", "583",
                       "--first-min-chars", "21", "--tts-env", str(env),
                       "--live-db", str(db), "--tts-max-calls", "1000"])
    assert code == 0
    printed = capsys.readouterr().out
    assert "sekrit-value" not in printed and "tts http://tts.invalid:8013" in printed
    rows = [json.loads(x) for x in (out / "turns.jsonl").read_text().splitlines()]
    assert rows and all(r.get("tts") for r in rows)
    assert all("[" not in s["input"] for s in spoken), "a stage tag reached the TTS"
    assert all(s["response_format"] == "pcm" for s in spoken)
    assert {s["auth"] for s in spoken} == {"Bearer sekrit-value"}
    first = [r["tts"] for r in rows if r["tts"]["calls"]]
    assert first and all(t["tts_first_byte_ms"] is not None for t in first)
    assert all(t["clauses"][0]["index"] == 0 and t["to_clause_ms"] is not None for t in first)
    cut = [r["tts"] for r in rows if r["kind"] == "cut"]
    assert cut and all(t["calls"] <= 1 for t in cut), "a barged reply kept speaking"
    many = [t for t in first if t["calls"] > 1]
    assert many and all(c.get("rtf") is not None for t in many for c in t["clauses"])
    summary = json.loads((out / "summary.json").read_text())
    assert summary["tts"]["tts_calls"] == len(spoken)
    assert json.loads((out / "meta.json").read_text())["session"] == "bench-587"


def test_the_cap_stops_calls_and_counts_them(tmp_path):
    bench = load("bench_587_cap", REPO / "tools" / "bench_587.py")
    from brain.gateway_voice.tts import StubTtsEngine

    tts = bench.TtsBench(url="stub", voice="v", model="m", key="", sample_rate=24000,
                         cutter={"first_max_chars": 120, "later_max_chars": 200,
                                 "first_min_words": 8, "first_min_chars": 21},
                         max_calls=1, live_db=str(tmp_path / "none.db"))
    tts.engine = StubTtsEngine()
    try:
        speech = tts.begin("t", "his")
        for delta in ("[EMOTION:happy] Right, of course it is. ", "I haven't got hands ",
                      "for butter anyway."):
            speech.feed(delta)
        speech.terminal()
        row = speech.wait({"requests": []})
    finally:
        tts.close()
    assert [c["chars"] for c in row["clauses"]] == [23, 38]
    assert row["calls"] == 1 and tts.skipped == 1
    assert row["clauses"][1]["skipped"] == "cap"
