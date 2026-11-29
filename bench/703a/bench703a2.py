"""Bench 703a (a): 700's faithful items re-run through the subconscious pass's
own call, N samples per arm. Uncollected (`.py` under bench/).

RAN AGAINST 44a74b037 (703 A as first committed, the order marks in). The
marks were then removed on planning's ruling, so `sc.STARTED_MARK`,
`sc.started_turn` and `sc.he_said` no longer exist and this script, as it
stands, runs only against that commit's tree.

Arms (the prompt is the system message; HE SAID is rendered by the tree's code):
  control     HEAD's prompts/subconscious.md (90fc30c55), HE SAID unmarked, no echo filter
  a           the tree's prompt, HE SAID marked (`he_said`), overheard echoes dropped
  a-no-rule8  as `a`, the prompt less rule 8 (its heading line and its four bullets)
  a-no-bad    as `a`, the prompt less the FOUR WRONG READS block (header and 12 lines)
  a-no-marks  as `a`, HE SAID unmarked and the prompt's sentence about the marks removed

Every arm uses the tree's renderers, schema, MAX_TOKENS and TEMPERATURE, and the
gateway's body shape (`gateway._body` + `complete_json`'s response_format), at
priority BENCH_PRIORITY (behind all live Tier B work). No store, no session.

argv: <b700 dir> <head prompts dir> <tree prompts dir> <out jsonl> <samples>
      <arms, comma-separated> [ids, comma-separated; default the faithful 50]
env:  HEXAPOD_BIND_ADDR, BRAIN_TIER_B_KEY (from the unit's EnvironmentFiles)
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import time
import urllib.request

from brain.mind_loop import subconscious as sc

URL = f"http://{os.environ['HEXAPOD_BIND_ADDR']}:8004/v1/chat/completions"
KEY = os.environ.get("BRAIN_TIER_B_KEY", "")
#: vLLM scheduling-policy priority: a lower value is served first. Live Tier B
#: work uses 0-2 (his turns 0, the pass 1); the bench sits behind all of it.
BENCH_PRIORITY = 10
FLOOR_KIB = 24 * 1024 * 1024

RULE8_HEAD = "8. DON'T READ AN ATTITUDE INTO HIS WORDS."
BAD_HEAD = "FOUR WRONG READS OF HIS WORDS (rule 8), close to real ones:"
MARK_SENTENCE = (" The turn of his that started this pass is marked `the turn that started this"
                 " pass`, and the reply you gave to it is `I said, after it:`: your answer came"
                 " AFTER his words, never before them.")


def mem_ok() -> bool:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) >= FLOOR_KIB
    return False


def blocks(path: str, head: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    cur = None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith(head):
            cur = line.split()[1]
            out[cur] = [line]
        elif line.startswith("### "):
            cur = None
        elif cur:
            out[cur].append(line)
    return out


TURN = re.compile(r"^\[t(\d+)\] ([^:]+): (.*)$")


def parse_sample(lines: list[str]) -> dict:
    item = {"events": [], "talk": [], "day": [], "seen": None, "frame": False,
            "thought": lines[2].strip().strip('"') if len(lines) > 2 else ""}
    sec = None
    for line in lines[1:]:
        s = line.strip()
        if line.startswith("EVENTS:"):
            sec = "ev"; continue
        if line.startswith("HE SAID"):
            sec = "he"; continue
        if line.startswith("DAY SO FAR"):
            sec = "day"; continue
        if line.startswith("SEEN"):
            item["seen"] = line.split(": ", 1)[1]; sec = None; continue
        if line.startswith("FRAME"):
            item["frame"] = True; sec = None; continue
        if line.startswith(("HE NEXT", "MOVED", "THOUGHT", "MEETS")):
            sec = None; continue
        if not s:
            continue
        if sec == "ev" and s.startswith("- "):
            item["events"].append(s[2:])
        elif sec == "he":
            item["talk"].append(s)
        elif sec == "day":
            m = re.match(r"\((\S+?)(?:/\S+)? (\d+)\) (.*?)\s+\[[\d:]+\]$", s)
            if m:
                item["day"].append({"kind": m.group(1), "strength": int(m.group(2)),
                                    "thought": m.group(3), "changed": ""})
    return item


def cut_block(text: str, head: str, lines: int) -> str:
    rows = text.split("\n")
    i = next(n for n, row in enumerate(rows) if row.startswith(head))
    return "\n".join(rows[:i] + rows[i + 1 + lines:])


def prompt_for(arm: str, head_dir: str, tree_dir: str) -> str:
    if arm == "control":
        return sc.load_prompt(head_dir)
    text = sc.load_prompt(tree_dir)
    if arm == "a-no-rule8":
        text = cut_block(text, RULE8_HEAD, 4)
    elif arm == "a-no-bad":
        text = cut_block(text, BAD_HEAD, 12)
    elif arm == "a-no-marks":
        assert MARK_SENTENCE in text
        text = text.replace(MARK_SENTENCE, "")
    return text


def build(item: dict, arm: str, prompt: str) -> tuple[list[dict], dict]:
    talk: list[sc.Said] = []
    last_his = None
    for line in item["talk"]:
        if "<<SUPERSEDED" in line:
            continue  # 687 is on main: a superseded fragment is not shown
        m = TURN.match(line)
        if m:
            tid = int(m.group(1))
            ago = m.group(2)
            minutes = 0 if ago == "just now" else int(ago.split()[0])
            talk.append(sc.Said(tid, line, at=-60.0 * minutes, words=m.group(3)))
            last_his = tid
        elif line.startswith(sc.I_SAID_UNASKED):
            talk.append(sc.Said(0, line, True))
        elif line.startswith(sc.I_SAID):
            talk.append(sc.Said(0, line, True, answers=last_his))
    events = []
    for i, text in enumerate(item["events"]):
        m = re.match(r'^\[t(\d+)\] he said to you: "(.*)"$', text)
        if m:
            events.append(sc.Event(sc.EV_HIS_TURN, "turns", int(m.group(1)), text, 0.9, 0.0,
                                   words=m.group(2)))
            continue
        m = re.match(r'^overheard: "(.*)"$', text)
        if m:
            events.append(sc.Event(sc.EV_OVERHEARD, "turns", -1 - i, text, 0.5, 0.0,
                                   words=m.group(1)))
            continue
        events.append(sc.Event(sc.EV_SEV, "ledger", -100 - i, text, 0.5, 0.0))
    changed: dict = {}
    if arm == "control":
        lines = [s.line for s in talk]
    else:
        kept = sc.without_his_echo(events, talk)
        changed["echo_dropped"] = len(events) - len(kept)
        events = kept
        started = None if arm == "a-no-marks" else sc.started_turn(events)
        lines = sc.he_said(talk, started)
        changed["marked"] = any(sc.STARTED_MARK in x for x in lines)
    if not events:
        return [], {**changed, "no_events": True}
    fresh = sc.render_fresh(events, room="", here=["Ryan"], turns=lines)
    tail = f"\n{sc.SEEN_LABEL} {item['seen']}" if item["seen"] else ""
    user = "\n\n".join([sc.render_wants([]), sc.render_stream([], item["day"]),
                        fresh + tail]) + sc.USER_SUFFIX
    return [{"role": "system", "content": prompt}, {"role": "user", "content": user}], changed


def call(messages: list[dict]) -> dict:
    body = {"model": "tier-b", "messages": messages, "priority": BENCH_PRIORITY,
            "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": sc.MAX_TOKENS, "temperature": sc.TEMPERATURE,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "subconscious", "schema": sc.schema(), "strict": True}}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", **({"Authorization": f"Bearer {KEY}"} if KEY else {})})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)
    raw = data["choices"][0]["message"]["content"]
    try:
        got = json.loads(raw)
    except ValueError:
        got = {"raw": raw}
    got["_ms"] = int((time.monotonic() - t0) * 1000)
    return got


def faithful_50(b700: str) -> list[str]:
    bins = {}
    for line in open(f"{b700}/bins.tsv", encoding="utf-8"):
        sid, b, *_ = line.rstrip("\n").split("\t")
        bins[sid] = b
    return sorted(random.Random(703).sample(sorted(s for s, b in bins.items()
                                                   if b == "faithful"), 50))


def main() -> None:
    b700, head_dir, tree_dir, out_path, samples, arms = sys.argv[1:7]
    ids = sys.argv[7].split(",") if len(sys.argv) > 7 else faithful_50(b700)
    arms_l = arms.split(",")
    prompts = {arm: prompt_for(arm, head_dir, tree_dir) for arm in arms_l}
    items = blocks(f"{b700}/2-sample-inputs.txt", "### S")
    print(f"items {len(ids)} arms {arms_l} samples {samples} temperature {sc.TEMPERATURE}"
          f" priority {BENCH_PRIORITY}", flush=True)
    with open(out_path, "a", encoding="utf-8") as out:
        for sid in ids:
            item = parse_sample(items[sid])
            for arm in arms_l:
                messages, changed = build(item, arm, prompts[arm])
                for k in range(int(samples)):
                    if not mem_ok():
                        print("STOP: MemAvailable under 24 GiB", flush=True)
                        return
                    got = call(messages) if messages else {
                        "kind": "nothing", "thought": "", "strength": 0, "_no_call": True}
                    out.write(json.dumps({"id": sid, "arm": arm, "sample": k + 1,
                                          "was": item["thought"], "eye_b": item["frame"],
                                          **changed, "got": got}) + "\n")
                    out.flush()
    print("done", flush=True)


if __name__ == "__main__":
    main()
