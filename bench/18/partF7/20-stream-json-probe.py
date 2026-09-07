#!/usr/bin/env python3
"""`ModelGateway.stream_json` against a stub engine. Task 18 Part F.7, F3.

The unit tests in `tests/rules/` stop at the pool's RPC (a fake gateway
records the `JsonRequest`); this probe runs the other half -- the real
`ModelGateway`, a real HTTP round trip, a real SSE stream -- and checks the
three things the finding turns on:

1. the body on the wire carries `response_format.json_schema` **and**
   `stream: true`, so the streamed comprehension is the same call the
   non-streamed one was, guided decoding included;
2. the reply parses to the same object `complete_json` would have returned,
   and the ledger row carries a real `ttft_ms` -- which is the prefill/decode
   split the 90 s deadline was never able to check itself against;
3. a call that asked for the past-prefill exemption **survives
   `abort_ambient`** once its first delta is out, and one that did not ask is
   aborted as before. That is the whole reason F3 moves this call to the
   streaming path.

    uv run python bench/18/partF7/20-stream-json-probe.py

No engine and no store: the stub is an `http.server` on localhost.
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from brain.gateway import (
    AMBIENT_EXEMPT_TAG,
    EXEMPT_PAST_PREFILL,
    GatewayConfig,
    JsonRequest,
    ModelGateway,
    TierConfig,
)

DIGEST = {"day_summary": "a long day at the desk", "events": ["the kettle boiled over"]}
SCHEMA = {"type": "object", "properties": {"day_summary": {"type": "string"}}}
#: The reply, cut into deltas the way an engine sends one.
CHUNKS = [json.dumps(DIGEST)[i:i + 12] for i in range(0, len(json.dumps(DIGEST)), 12)]
BODIES: list[dict] = []
#: Seconds between deltas, so the probe can abort mid-stream on purpose.
DELAY_S = 0.0


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_a):  # noqa: D102 - quiet
        return

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        BODIES.append(body)
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for i, text in enumerate(CHUNKS):
            chunk = {"choices": [{"index": 0, "delta": {"content": text}}]}
            try:
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                self.wfile.flush()
            except BrokenPipeError:
                return
            if DELAY_S and i == 0:
                time.sleep(DELAY_S)
        usage = {"choices": [], "usage": {"prompt_tokens": 70000, "completion_tokens": 16,
                                          "prompt_tokens_details": {"cached_tokens": 0}}}
        self.wfile.write(f"data: {json.dumps(usage)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


def request(**tags) -> JsonRequest:
    return JsonRequest(
        tier="a", priority=2, deadline_s=30.0, schema=SCHEMA, schema_name="digest",
        messages=[{"role": "user", "content": "the day"}], max_tokens=1600,
        tags={"consumer": "becoming.comprehend", "component": "nightly", **tags},
    )


async def main() -> int:
    global DELAY_S
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    gateway = ModelGateway(config=GatewayConfig(
        a=TierConfig(base_url=url, served_model_name="tier-a", api_key=""),
        b=TierConfig(base_url=url, served_model_name="tier-b", api_key="")))
    ok = True

    def check(label: str, got, want=True) -> None:
        nonlocal ok
        good = (got == want)
        ok = ok and good
        print(f"{'PASS' if good else 'FAIL'}  {label}: {got!r}"
              + ("" if good else f" (wanted {want!r})"))

    try:
        # 1. the round trip and the body on the wire
        out = await gateway.stream_json(request())
        check("the object comes back parsed", out, DIGEST)
        body = BODIES[-1]
        check("stream: true", body.get("stream"))
        check("stream_options.include_usage", body["stream_options"]["include_usage"])
        fmt = body.get("response_format") or {}
        check("response_format.type", fmt.get("type"), "json_schema")
        check("json_schema.name", (fmt.get("json_schema") or {}).get("name"), "digest")
        check("json_schema.strict", (fmt.get("json_schema") or {}).get("strict"))
        check("json_schema.schema", (fmt.get("json_schema") or {}).get("schema"), SCHEMA)
        check("priority forwarded", body.get("priority"), 2)
        check("max_tokens forwarded", body.get("max_tokens"), 1600)
        row = list(gateway.ledger)[-1]
        row = row if isinstance(row, dict) else row.as_dict()
        check("one ledger row, method", row["method"], "stream_turn")
        check("ttft_ms is real", row["ttft_ms"] is not None and row["ttft_ms"] > 0)
        check("prompt tokens from the engine", row["prompt_tokens"], 70000)

        # 2. the exemption, mid-stream
        DELAY_S = 1.5
        for label, tags, expect in (
            ("exempt call survives the abort", {AMBIENT_EXEMPT_TAG: EXEMPT_PAST_PREFILL}, True),
            ("a call that did not ask is aborted", {}, False),
        ):
            task = asyncio.ensure_future(gateway.stream_json(request(**tags)))
            await asyncio.sleep(0.6)          # past the first delta, mid-stream
            in_flight = gateway.ambient_in_flight("a")
            gateway.abort_ambient(tier="a", reason="voice")
            try:
                got = await task
                survived = got == DIGEST
            except Exception as exc:  # noqa: BLE001
                survived = False
                print(f"      ({type(exc).__name__}: {exc})")
            check(label, survived, expect)
            check(f"  past_prefill seen while in flight ({label})",
                  bool(in_flight) and in_flight[0]["past_prefill"])
    finally:
        server.shutdown()
        await gateway.aclose()
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
