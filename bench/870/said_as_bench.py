"""BRIEF 870 bench (1): what the card call returns as `said_as`, per page.

For every page `blocks.pages_on_turn` would hold (the prelude's own read,
`prelude.pages_rows`), the SAME card call the night leg and 869's day call
make (`page_cards.rows_shown` -> `page_cards.ask_card`: the same prompt,
schema, ceiling, retry and refusal checks) is made against Tier A at `--base`
(the address in the live argv). The reply is NOT written: the store is opened
with `Store.open_read_only` only, and `said_as` is put through the write's own
filter (`page_cards.accept_said_as`) into the JSON file `--out`, one entry a
page, with the page's names and the store's lexicon (the arm script's input).

Its own consumer tag (`CONSUMER`) and its own user (`USER`); there is no
session on this path and nothing goes to session 'reachy'. Resumable by page
id: a page already in `--out` with a `said_as` is not asked again. Writes
`--out` after every page (atomic replace).

Run (on gx10-1, from a worktree at this branch):

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \\
    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
    uv run python bench/870/said_as_bench.py --db <live store path> \\
        --base http://<tier A host:port from the live argv> --out bench/870/said_as.json

`--key-file F --key-name N` reads ONE name from an env file with a
non-executing parser, for a keyed engine; never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.request
from typing import Any

CONSUMER = "bench870.said_as"
USER = "bench-870"


def env_value(path: str, name: str) -> str:
    """ONE name from an env file, parsed, never executed or printed."""
    for line in pathlib.Path(path).read_text().splitlines():
        s = line.strip()
        if s.startswith("export "):
            s = s[7:]
        if s.startswith(name + "="):
            return s.split("=", 1)[1].strip().strip("'\"")
    return ""


class TierA:
    """`complete_json` as the pool's proxy has it, posting the gateway's own
    body (`gateway._body`'s fields: thinking off, the JUDGING sampling row,
    the strict json_schema response format) straight to Tier A."""

    def __init__(self, base: str, model: str, key: str = "") -> None:
        from brain.gateway import AMBIENT_PRIORITY
        from brain.turn import sampling

        self.base, self.model, self.key = base.rstrip("/"), model, key
        self.priority = AMBIENT_PRIORITY
        self.sampling = sampling.request_kwargs(sampling.JUDGING)
        self.calls: list[dict[str, Any]] = []

    def complete_json(self, messages: Any, schema: Any, *, schema_name: str = "response",
                      max_tokens: int | None = None, deadline_s: float | None = None,
                      consumer: str = "") -> Any:
        del consumer  # the bench's own tag, never the leg's
        body: dict[str, Any] = {
            "model": self.model, "messages": list(messages), "priority": self.priority,
            "chat_template_kwargs": {"enable_thinking": False}, "user": USER,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": schema_name, "schema": dict(schema), "strict": True}},
            **self.sampling}
        if max_tokens is not None:
            body["max_tokens"] = int(max_tokens)
        headers = {"Content-Type": "application/json", "X-Consumer": CONSUMER}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        req = urllib.request.Request(self.base + "/v1/chat/completions",
                                     data=json.dumps(body).encode(), headers=headers)
        t0 = time.monotonic()
        with urllib.request.urlopen(req, timeout=float(deadline_s or 300.0)) as r:
            data = json.loads(r.read())
        choice = data["choices"][0]
        self.calls.append({"s": round(time.monotonic() - t0, 2),
                           "finish_reason": choice.get("finish_reason"),
                           "usage": data.get("usage")})
        return json.loads(choice["message"]["content"])


class Ctx:
    def __init__(self, gateway: Any) -> None:
        self.gateway = gateway


def lexicon_data(lex: Any) -> dict[str, Any]:
    return {"carried": dict(lex.carried), "named": sorted(lex.named),
            "subjects": int(lex.subjects),
            "names": [[t, [sorted(n) for n in ns]] for t, ns in lex.names]}


def save(out: pathlib.Path, data: dict[str, Any]) -> None:
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
    os.replace(tmp, out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="", help="served model name; /v1/models' first if unset")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--key-file", default="")
    ap.add_argument("--key-name", default="")
    args = ap.parse_args()

    from brain.context import blocks
    from brain.context.prelude import pages_rows
    from brain.store import Store
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    from mind import page_cards, pages

    key = env_value(args.key_file, args.key_name) if args.key_file and args.key_name else ""
    model = args.model
    if not model:
        req = urllib.request.Request(args.base.rstrip("/") + "/v1/models", headers=(
            {"Authorization": f"Bearer {key}"} if key else {}))
        with urllib.request.urlopen(req, timeout=30) as r:
            model = json.loads(r.read())["data"][0]["id"]
    out = pathlib.Path(args.out)
    data: dict[str, Any] = json.loads(out.read_text()) if out.exists() else {}
    data.setdefault("pages", {})
    data.update({"consumer": CONSUMER, "user": USER, "model": model, "base": args.base})

    store = Store.open_read_only(args.db)
    try:
        built = pages_rows(store) or {}
        data["lexicon"] = lexicon_data(built["lexicon"]) if built.get("lexicon") else {}
        entries = blocks.pages_on_turn(built.get("pages"), built.get("names"))
        print(f"pages on turn: {len(entries)}; done already: "
              f"{sum(1 for e in entries if 'said_as' in data['pages'].get(e['id'], {}))}",
              flush=True)
        gateway = TierA(args.base, model, key)
        asked = 0
        for entry in entries:
            pid = str(entry["id"])
            if "said_as" in data["pages"].get(pid, {}):
                continue
            if args.limit and asked >= args.limit:
                break
            page = pages.load_page(store, pid)
            row: dict[str, Any] = {"name": entry["name"], "names": list(entry["names"]),
                                   "stored_said_as": (page or {}).get("said_as")}
            if page is None:
                row["why"] = "page gone"
                data["pages"][pid] = row
                save(out, data)
                continue
            shown = page_cards.rows_shown(store, page, day=robot_day(time.time(), DEFAULT_TZ))
            t0 = time.monotonic()
            reply, why, tries = page_cards.ask_card(store, Ctx(gateway), page, shown,
                                                    pid=pid, started=page_cards.turn_clock())
            asked += 1
            row.update({"s": round(time.monotonic() - t0, 2), "why": why, "tries": len(tries),
                        "shown": len(shown)})
            if reply is not None:
                kept, refused = page_cards.accept_said_as(reply.get("said_as"))
                row.update({"said_as": kept, "said_as_raw": reply.get("said_as"),
                            "said_as_refused": refused})
            data["pages"][pid] = row
            save(out, data)
            print(f"{pid}: {row.get('said_as', why)}", flush=True)
    finally:
        store.close()
    print(f"asked {asked}; out {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
