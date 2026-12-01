"""722 SHORT BENCH: the helper's top three words, each at three strengths,
against an unbiased arm, on twenty rebuilt turns. Tier A on gx10-1 only.

WHAT IS REBUILT (the `turn_request` rows carry lengths and hashes, never the
text, so a prompt cannot be replayed byte for byte):
  * the system message: the brain's own bootstrap head, `load_bootstrap` +
    `render_bootstrap` over gx10-1's live tree `prompts/` (34aaeeb97) with
    its live `~/.local/state/hexapod/prompts/SOUL.md` override. NOT rebuilt:
    the tools block, recall, the room/scene block, the self block, the
    directive -- everything the assembler adds after the bootstrap head.
  * the history: the twelve rows before the turn on session 'reachy' that are
    his words (`is_his_words`) or its spoken/cut replies, verbatim (its
    replies keep their action tags, as the live history does).
  * the turn: one of his twenty most recent voice turns in the pull's last
    seven days whose next assistant row was spoken.
  * the sampling: the live reply's, read from the newest `turn_request` rows
    (temperature 0.7, top_p 0.95, top_k 20, max_tokens 512, thinking off), and
    a fixed seed per turn (722000 + i) shared by every arm, so an arm differs
    from the unbiased one by its bias alone.
Each entry is expanded by the SHIPPED code (`brain.console.word_bias`) through
Tier A's own /tokenize, the common words from the same pull (30 days).
The run (03:39-03:53Z) imported `check_entries` from `brain.turn.word_bias`; it
moved, unchanged, to `brain.console.word_bias` before the commit (613's scan).
Calls: one at a time, priority 2, `user` = bench-722-<arm>-<i>, never 'reachy'.

Run (gx10-2, from the worktree):
  UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
  PYTHONPATH=brain/src:mind/src:body/src:perception/src \
  uv run python bench/722/bench_722.py <corpus30.json> <live_prompts dir> bench/722/calls_722.jsonl
"""
import json
import os
import pathlib
import subprocess
import sys
import time

from brain.console import word_bias as wbmod
from brain.context.bootstrap import load_bootstrap, render_bootstrap
from brain.context.emotion_tags import strip_tags
from brain.row_keys import is_his_words
from brain.turn import word_bias as wb

SSH = ["ssh", "ryan@192.168.88.1"]
ENGINE = "http://127.0.0.1:18300"
MODEL = "qwen3.8-flash-next"
WORDS = ("one", "right", "still")
STRENGTHS = ("light", "medium", "strong")
SAMPLING = {"temperature": 0.7, "top_p": 0.95, "top_k": 20, "max_tokens": 512}


def post(path: str, body: dict) -> dict:
    r = subprocess.run(SSH + [f"curl -s -m 180 {ENGINE}{path} -H 'Content-Type: application/json' -d @-"],
                       input=json.dumps(body), capture_output=True, text=True, timeout=200)
    return json.loads(r.stdout)


def encode(text: str):
    d = post("/tokenize", {"model": MODEL, "prompt": text, "add_special_tokens": False,
                           "return_token_strs": True})
    return d["tokens"], d["token_strs"]


def box_clock() -> str:
    return subprocess.run(SSH + ["date -u +%FT%TZ"], capture_output=True, text=True).stdout.strip()


def main(corpus_path: str, prompts_dir: str, out_path: str) -> None:
    rows = json.load(open(corpus_path))
    last_ts = rows[-1]["ts"]
    import datetime as dt
    now = dt.datetime.fromisoformat(last_ts.replace("Z", "+00:00"))
    week = (now - dt.timedelta(days=7)).isoformat()[:19]
    convo = [r for r in rows if is_his_words(r)
             or (r["role"] == "assistant" and r["speech_outcome"] in ("spoken", "cut"))]
    picks = []
    for k, r in enumerate(convo):
        if (r["role"] == "user" and r["source"] == "voice" and r["ts"] >= week
                and k + 1 < len(convo) and convo[k + 1]["role"] == "assistant"
                and convo[k + 1]["speech_outcome"] == "spoken" and len((r["text"] or "").split()) >= 3):
            picks.append(k)
    picks = picks[-20:]
    pdir = pathlib.Path(prompts_dir)
    system = render_bootstrap(load_bootstrap(pdir / "tree" / "prompts", state_dir=pdir / "state"))
    turns = []
    for k in picks:
        hist = convo[max(0, k - 12):k]
        msgs = [{"role": "system", "content": system}]
        msgs += [{"role": "user" if h["role"] == "user" else "assistant", "content": h["text"] or ""}
                 for h in hist]
        msgs.append({"role": "user", "content": convo[k]["text"]})
        turns.append({"turn_id": convo[k]["id"], "ts": convo[k]["ts"], "messages": msgs})

    corpus = {"its": [{"ts": r["ts"], "text": strip_tags(r["text"] or "")} for r in rows
                      if r["role"] == "assistant" and r["speech_outcome"] == "spoken"],
              "his": [{"ts": r["ts"], "text": r["text"] or ""} for r in rows if is_his_words(r)]}
    common = wbmod.common_from(corpus)
    arms: dict[str, dict] = {"none": {}}
    expansions = {}
    for word in WORDS:
        for strength in STRENGTHS:
            entry = wbmod.check_entries([{"text": word, "strength": strength}])[0]
            ex = wbmod.expand_all([entry], encode, common)
            expansions[f"{word}/{strength}"] = ex[0]
            arms[f"{word}-{strength}"] = wb.request_fields(wb.compile_groups(ex), wb.SPEAKING)
    meta = {"system_chars": len(system), "turns": [{"turn_id": t["turn_id"], "ts": t["ts"],
                                                    "messages": len(t["messages"])} for t in turns],
            "common_words": len(common), "arms": arms, "expansions": expansions,
            "sampling": SAMPLING, "start_box_clock": box_clock()}
    pathlib.Path(out_path).with_suffix(".meta.json").write_text(json.dumps(meta, indent=1))
    done = set()
    if os.path.exists(out_path):
        done = {(json.loads(ln)["arm"], json.loads(ln)["i"]) for ln in open(out_path) if ln.strip()}
    with open(out_path, "a") as f:
        for i, t in enumerate(turns):
            for arm, fields in arms.items():
                if (arm, i) in done:
                    continue
                body = {"model": MODEL, "messages": t["messages"], **SAMPLING, "priority": 2,
                        "seed": 722000 + i, "user": f"bench-722-{arm}-{i}",
                        "chat_template_kwargs": {"enable_thinking": False}, **fields}
                t0 = time.time()
                d = post("/v1/chat/completions", body)
                text = d["choices"][0]["message"]["content"] if "choices" in d else None
                f.write(json.dumps({"arm": arm, "i": i, "turn_id": t["turn_id"], "text": text,
                                    "error": None if text is not None else d,
                                    "ms": round((time.time() - t0) * 1000),
                                    "completion_tokens": (d.get("usage") or {}).get("completion_tokens")})
                        + "\n")
                f.flush()
                print(arm, i, "ok" if text is not None else d, flush=True)
    meta["end_box_clock"] = box_clock()
    pathlib.Path(out_path).with_suffix(".meta.json").write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
