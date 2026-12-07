#!/usr/bin/env python3
"""Brief 859e: the first standing text of an ask, from every note it has held.

personality.md 4 (the ask paragraph), audit row 4.2. An ask's kept notes are
a window of twelve; t55029 (a new name for itself) has held far more than
twelve distinct notes, so every pass built on the last hour only and its first
findings were out of its sight. 859e gives the ask ONE standing text beside
his words and outside the twelve (`mind.asked.STANDING_TEXT`), restated by a
pass whenever a note has left the twelve since it was last written. This
tool writes the first one, in two steps.

--draft OUT: ONE ambient call to Tier A over the ask's distinct notes, oldest
    first, and his words held on it, asking where its thinking stands in two
    or three sentences in the same form a pass is asked for (`REFLECT
    STANDING: ...`, read back by `mind.asked.standing_from`). The notes come
    from the ledger and the row: every note an `asked.merged` row into the ask
    names as having left the twelve (`why: older`; a `repeat` repeats a kept
    one and is not distinct), the twelve now kept, and the lines kept by any
    pass on it after the last merge (its reply, parsed as the pass parsed
    it). Exact repeats are taken once. The store is opened READ-ONLY and
    nothing is written to it. The call carries a BENCH session id
    (`BENCH_SESSION`), never the robot's; it goes at the ambient priority (1)
    as the subject call does. Tier A's address is `--tier-a-url`, else the
    brain env file's `BRAIN_TIER_A_URL`, read ONE NAME at a time by a parser
    that executes nothing and prints no value. The draft (the text, its
    request time, the counts, the reply) goes to the file named by OUT, or
    to `DRAFT_DIR/standing-<id>-<UTC stamp>.json`; its path is printed.

--apply FILE: the draft's text written to the item as its standing text
    (`mind.asked.write_standing`) and its `asked.standing` ledger row
    (by `catch_up_859e`). REFUSED while `brain.service` is active
    (`systemctl --user is-active`: the brain holds `mind.asked` and a write
    under it can be undone). One row write, one ledger row; nothing deleted.

USAGE
    tools/catch_up_859e_standing.py --draft [OUT] [--id t55029] [--db PATH]
        [--tier-a-url URL] [--env-file PATH]
    tools/catch_up_859e_standing.py --apply FILE [--db PATH]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV_FILE = Path.home() / ".config/hexapod/brain.env"
DRAFT_DIR = Path.home() / "build/catch_up_859e"
DEFAULT_ID = "t55029"
BY = "catch_up_859e"
BRAIN_UNIT = "brain.service"
#: The call's session: a bench one, never the robot's (CLAUDE.md).
BENCH_SESSION = "bench-859e"
NOTED_KINDS = ("NOTE", "REFLECT", "REMEMBER", "IDEA")
PRIORITY = 1
DEADLINE_S = 240.0
MAX_TOKENS = 700
STANDING_SYSTEM = (
    "You are the robot's inner life: the thinking it does between conversations, for "
    "itself. Nobody is waiting and nobody will hear this. He asked you to think something "
    "over, and you have kept many notes on it over many passes; most of them are no longer "
    "shown to you when you think about it. Read them all, oldest first, and his own words "
    "on it, which are his and not yours. Then write ONE line and nothing else:\n"
    "REFLECT STANDING: <two or three sentences on where it stands now: the candidates "
    "still live, with the reason for each; what you have ruled out; what you lean to>\n"
    "Only what the notes and his words say; never invent. Never say what you will do.")


# ------------------------------------------------------------- the env file


def env_value(path: Path, key: str) -> str:
    """ONE key, by name, out of a `KEY=value` env file: last assignment wins,
    nothing executed, no other line returned. "" when absent."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    value = ""
    for raw in lines:
        line = raw.strip()
        if line.startswith(f"{key}="):
            value = line[len(key) + 1:].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
    return value


# ------------------------------------------------------------- the notes


def _payload(row: Mapping[str, Any]) -> dict[str, Any]:
    got = row.get("json")
    if isinstance(got, Mapping):
        return dict(got)
    try:
        return dict(json.loads(str(got or "{}")))
    except (TypeError, ValueError):
        return {}


def kept_lines(reply: str) -> list[str]:
    """What a pass kept on the ask, as `note_pass` keeps it: its NOTE,
    REFLECT, REMEMBER and IDEA lines and its closing THOUGHT."""
    from brain.mind_loop import deliver

    _r, effects, _p, _t = deliver.parse_output(reply, effect_re=deliver.INNER_LIFE_RE)
    out = [str(e.get("text") or e.get("subject") or "") for e in effects
           if e.get("kind") in NOTED_KINDS]
    gist = deliver.parse_thought(reply)
    out += [gist] if gist else []
    return [" ".join(t.split()) for t in out if t.strip()]


def notes_of(store: Any, ident: str) -> dict[str, Any]:
    """`{item, notes: [{at, text, from}], merged_rows, later_passes}`: every
    distinct note the ask has held, oldest first (see the module doc)."""
    from mind import asked

    item = asked.find(asked.copy_state(store), ident)
    if item is None:
        raise SystemExit(f"refused: no ask {ident}")
    rows = store.query("ledger", where={"source": asked.LEDGER_SOURCE}, order="id asc")
    found: list[dict[str, Any]] = []
    last_merge = 0
    merged = 0
    for row in rows:
        body = _payload(row)
        if body.get("event") == asked.EV_MERGED and str(body.get("into")) == ident:
            merged += 1
            last_merge = max(last_merge, int(row.get("id") or 0))
            found += [{"at": n.get("at"), "text": str(n.get("text") or ""), "from": "merged"}
                      for n in body.get("left") or () if n.get("why") == "older"]
    found += [{"at": n.get("at"), "text": str(n.get("text") or ""), "from": "kept"}
              for n in item.get("notes") or () if isinstance(n, Mapping)]
    later = 0
    for row in rows:
        body = _payload(row)
        if (int(row.get("id") or 0) > last_merge and body.get("event") == asked.EV_PASS
                and str(body.get("id")) == ident and body.get("run_id")
                and not body.get("slipped")):
            reply = store.query("turns", where={"run_id": str(body["run_id"]),
                                                "role": "assistant"}, order="id desc", limit=1)
            if reply:
                later += 1
                found += [{"at": epoch_of(row), "text": t, "from": "pass"}
                          for t in kept_lines(str(reply[0].get("text") or ""))]
    seen: set[str] = set()
    notes: list[dict[str, Any]] = []
    for n in sorted(found, key=lambda n: float(n.get("at") or 0.0)):
        text = " ".join(n["text"].split())
        if not text or text in seen or asked.is_standing_line(text):
            continue
        seen.add(text)
        notes.append({**n, "text": text})
    return {"item": item, "notes": notes, "merged_rows": merged, "later_passes": later}


def epoch_of(row: Mapping[str, Any]) -> float:
    from mind.common import epoch

    return float(epoch(row.get("ts")) or 0.0)


def prompt(item: Mapping[str, Any], notes: list[Mapping[str, Any]]) -> str:
    from mind.common import iso

    from mind import asked

    his = [f"- {iso(float(h.get('at') or 0.0))[:16]}Z \"{h.get('text')}\""
           for h in item.get(asked.HIS) or () if isinstance(h, Mapping)]
    kept = [f"{k + 1}. {iso(float(n.get('at') or 0.0))[:16]}Z {n['text']}"
            for k, n in enumerate(notes)]
    return (f"He asked you to think this over: \"{item.get('what')}\""
            + (f" (what he means: {item['subject']})" if item.get("subject") else "") + ".\n\n"
            + "What he has said on it since he asked (his words, not yours):\n"
            + ("\n".join(his) if his else "- nothing") + "\n\n"
            + f"Every note you have kept on it, oldest first ({len(kept)}):\n"
            + "\n".join(kept))


def gateway(url: str, model: str) -> Any:
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    tier = TierConfig(base_url=url, served_model_name=model)
    return ModelGateway(GatewayConfig(a=tier, b=tier))


async def ask_tier_a(gw: Any, text: str) -> str:
    from brain.gateway.types import CompletionRequest
    from brain.turn import sampling

    request = CompletionRequest(
        tier="a", priority=PRIORITY, deadline_s=DEADLINE_S,
        messages=[{"role": "system", "content": STANDING_SYSTEM},
                  {"role": "user", "content": text}],
        max_tokens=MAX_TOKENS, **sampling.request_kwargs(sampling.THINKING),
        tags={"consumer": "catch_up_859e.standing", "session_id": BENCH_SESSION})
    got = await gw.complete(request)
    return str(getattr(got, "text", "") or "")


def draft(db: str, ident: str, out: str | None, *, url: str, model: str,
          call: Any = None) -> dict[str, Any]:
    """The draft: read, ONE call, the text written to a file. `call` (tests)
    stands in for the gateway: `call(system, user) -> reply`."""
    from brain.store import Store
    from mind.common import iso

    from mind import asked

    with Store.open_read_only(db) as store:
        got = notes_of(store, ident)
    text = prompt(got["item"], got["notes"])
    asked_at = time.time()
    if call is not None:
        reply = str(call(STANDING_SYSTEM, text))
    else:
        if not url:
            raise SystemExit("refused: no Tier A address (--tier-a-url, or "
                             "BRAIN_TIER_A_URL in the env file)")

        async def run() -> str:
            gw = gateway(url, model)
            try:
                return await ask_tier_a(gw, text)
            finally:
                await gw.aclose()

        reply = asyncio.run(run())
    standing = asked.standing_from(reply.splitlines())
    if not standing:
        raise SystemExit(f"refused: the reply held no {asked.STANDING_HEAD} line "
                         f"({len(reply)} chars); nothing written")
    path = Path(out) if out else DRAFT_DIR / (
        f"standing-{ident}-{iso(asked_at)[:19].replace(':', '')}Z.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"id": ident, "standing": standing, "requested_at": iso(asked_at),
              "requested_epoch": round(asked_at, 3), "session_id": BENCH_SESSION,
              "notes": len(got["notes"]), "his": len(got["item"].get(asked.HIS) or ()),
              "merged_rows": got["merged_rows"], "later_passes": got["later_passes"],
              "prompt_chars": len(text), "reply": reply}
    path.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    return {**record, "path": str(path)}


# ------------------------------------------------------------- apply


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply(db: str, draft_file: str, *, now: float) -> dict[str, Any]:
    from brain.store import Store
    from mind.common import cas_update

    from mind import asked

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds mind.asked and would undo this")
    record = json.loads(Path(draft_file).read_text())
    ident = str(record.get("id") or "")
    text = str(record.get("standing") or "")
    if not ident or not text.strip():
        raise SystemExit(f"refused: {draft_file} holds no id or no standing text")
    with Store.open(db) as store:
        made: dict[str, Any] = {}

        def op(state: dict[str, Any]) -> None:
            made.clear()
            item = asked.find(state, ident)
            if item is None or item.get("state") not in (asked.OPEN, asked.HAS):
                return
            row = asked.write_standing(item, text, now=now, run_id="")
            if row is not None:
                made.update(row, by=BY, drafted_at=record.get("requested_at"))

        wrote = cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
        if wrote is None or not made:
            raise SystemExit(f"refused: asked.{ident} is not held, or the row did not write")
        asked._ledger(store, made)
    return {"written": True, "id": ident, "chars": len(made["text"]),
            "old_chars": len(made["old"])}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--id", default=DEFAULT_ID)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--draft", nargs="?", const="", default=None, metavar="OUT")
    mode.add_argument("--apply", default=None, metavar="FILE")
    ap.add_argument("--tier-a-url", default=None)
    ap.add_argument("--env-file", default=str(ENV_FILE))
    args = ap.parse_args(argv)
    if args.apply is not None:
        print(json.dumps(apply(args.db, args.apply, now=time.time()), indent=1))
        return 0
    env = Path(args.env_file)
    url = args.tier_a_url or env_value(env, "BRAIN_TIER_A_URL")
    model = env_value(env, "BRAIN_TIER_A_MODEL") or "tier-a"
    got = draft(args.db, args.id, args.draft or None, url=url, model=model)
    print(json.dumps({k: got[k] for k in ("path", "id", "requested_at", "session_id", "notes",
                                          "his", "merged_rows", "later_passes", "standing")},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
