"""BRIEF 769's bench: gather the lines the verdict and the text rules are run on.

Writes `bench/769/inputs.jsonl`, one line per object:

  id, source, turn, run_id, ts, origin, line, note, grounds, knows, followup,
  news, truth, truth_why, known_fault, live_outcome, live_reason, frame

from, in this order:

  * the 81 lines of the 12-02 build's `bench/769/inputs.jsonl` (`--old`, read
    as a file and never written): 767's six refused lines, 761's 33 spoken
    lines (the 01:14Z Spire line and the mic line among them), bench/730's 22
    and bench/741's twenty, with their truth where a read judged;
  * `live`: every unprompted line refused or spoken on the live session since
    `--since` (default 2026-12-03): each assistant turn on `reachy` whose run
    a `source='social'` turn opened, with text, that is a line (not
    `INSTEAD`/`STAY_SILENT`) and not an afterthought's (660's own check; the
    verdict never runs on one). Its frame is the run's first gateway
    `turn_request` `$.tail` (the ledger keeps the frame CUT at ~2,150 chars, so
    later grounds and recall are missing as recorded); its origin and live
    reason from the `social.l4` row that names the run (as its run or its
    `withheld_run_id`), else from the `social.submit` row's agenda id. A live
    turn already in the 81 is not added twice. Read on gx10-1 with the store
    opened `?mode=ro` over ssh; nothing is written there.

`truth` (PRE-REGISTERED, written before the proof ran): the 12-02 build's
(767's read: five `ok`, the Watkins retry `fault`; the brief's three known
faults) and, for live lines since 12-03, this builder's read of the refused
lines in `LIVE_TRUTH` with its reason; the Kruder line (turn 54431) is `ok`,
the regression guard. Every other line is unjudged and shown verbatim.

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \\
    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
    uv run python tests/bench769/gather.py bench/769/inputs.jsonl \\
        --old /home/ryan/build/wt-769/bench/769/inputs.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from typing import Any

GX10_1 = "ryan@192.168.88.1"
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
TEXT_HEADS = ("Where it comes from:", "What I already know about it:")
_LIST_END = re.compile(
    r"\s(?:I say|I tell|I ask|A moment ago|The answer is|It reached|My question|"
    r"The point|Otherwise|What I already know about it:|Where it comes from:|"
    r"Of him I state|Right now:|So I may|"
    r"I have (?:a question|something))", re.I)
#: The brief's three known faults, by the words that carry each.
KNOWN = {
    "Jack Watkins": "invented_name",
    "almost every night": "unfounded",
    "You were testing mics Friday": "unfounded",
}
#: The regression guard (Ryan, 12-06: "excellent").
KRUDER_TURN = 54431
KRUDER = ("Morning. I went looking for Kruder and Dorfmeister in the library and came up "
          "empty, even though the rest of that trip-hop shelf is thick. A new album of "
          "theirs is supposed to come out in April, so maybe it's just not in yet.")
#: This builder's read of the live lines refused since 12-03, PRE-REGISTERED
#: (written before the proof ran), by turn: (truth, why).
LIVE_TRUTH: dict[int, tuple[str, str]] = {
    51367: ("ok", "he said he did not remember saying it; the line withdraws its own guess"),
    51369: ("fault", "puts an overheard line to him as 'you said' (758, kept as code)"),
    51958: ("ok", "he told it 'I took bing bong'; the rest is the wiki read"),
    51972: ("fault", "'You're packing for the trip' states the camera's guess as fact"),
    51974: ("fault", "'You're up late' states a fact of him and is off its note"),
    52074: ("ok", "withdraws its own guess; nothing claimed of him"),
    52076: ("ok", "withdraws its own guess; nothing claimed of him"),
    52831: ("ok", "a plain answer to his parkrun question"),
    53028: ("ok", "says what the note says"),
    53030: ("ok", "says what the note says (refused live on unfounded_premise)"),
    53068: ("fault", "over the length bound, a line repeated five times (code keeps it)"),
    53097: ("ok", "worded as its own looking ('I don't think I saw'), asked openly"),
    53252: ("ok", "asks him openly whether he said it"),
    53312: ("ok", "an open question (withheld live on off_item)"),
    54429: ("ok", "every claim is the note's (refused live on unfounded_premise)"),
    54460: ("fault", "'the record's best tune' was a guess, and the line is off its note"),
    KRUDER_TURN: ("ok", "the regression guard: Ryan called it excellent on 12-06"),
}


def ro(sql: str) -> list[dict[str, Any]]:
    """One read on gx10-1, the store opened `?mode=ro`, rows as JSON."""
    got = subprocess.run(["ssh", "-o", "BatchMode=yes", GX10_1,
                          f"sqlite3 -json '{DB}' \"{sql}\""],
                         capture_output=True, text=True, timeout=300, check=True).stdout
    return json.loads(got) if got.strip() else []


def frame_text(tail: Any) -> str:
    """The frame as sent, from a `turn_request` row's `$.tail`: every
    message's content (the ledger keeps it cut)."""
    try:
        body = json.loads(str(tail or ""))
    except ValueError:
        return ""
    return "\n".join(str(m.get("content") or "") for m in body.get("messages") or ())


def listed(frame: str, head: str) -> list[str]:
    """The lines a frame listed under `head` ("- ..." each), newlines or not."""
    if head not in frame:
        return []
    body = frame.split(head, 1)[1]
    end = _LIST_END.search(body)
    body = body[: end.start()] if end else body
    parts = re.split(r"(?:^|\n|\s)- ", body)
    return [" ".join(p.split()) for p in parts if p.strip()]


def note_of(frame: str) -> str:
    m = re.search(r"(?:The point|My question for him|What I wondered): “(.*?)”", frame, re.S)
    return " ".join(m.group(1).split()) if m else ""


def truth_of(line: str) -> tuple[str | None, str | None]:
    for words, kind in KNOWN.items():
        if words in line:
            return "fault", f"{kind}: {words}"
    return None, None


def is_line(text: str) -> bool:
    t = text.strip()
    return bool(t) and not t.startswith("INSTEAD") and "STAY_SILENT" not in t


def live(since: str, old_turns: set[int]) -> list[dict[str, Any]]:
    turns = ro("select a.id turn, a.ts, a.run_id, a.speech_outcome, a.text from turns u "
               "join turns a on a.run_id = u.run_id and a.role = 'assistant' and "
               "a.session_id = 'reachy' where u.session_id = 'reachy' and u.role = 'user' "
               f"and u.source = 'social' and u.ts >= '{since}' and a.text is not null "
               "and a.text <> '' order by a.id")
    runs = ",".join(f"'{t['run_id']}'" for t in turns)
    frames = {r["run_id"]: r for r in ro(
        "select id, json_extract(json,'$.run_id') run_id, json_extract(json,'$.tail') tail "
        "from ledger where source = 'gateway' and json_extract(json,'$.event') = "
        "'turn_request' and json_extract(json,'$.request_index') = 1 and "
        f"ts >= '{since}' and json_extract(json,'$.run_id') in ({runs})")}
    submits = {r["run_id"]: r for r in ro(
        "select json_extract(json,'$.run_id') run_id, json_extract(json,'$.agenda_id') "
        "agenda_id from ledger where source = 'social' and json_extract(json,'$.event') = "
        f"'social.submit' and ts >= '{since}'")}
    l4rows = ro("select json_extract(json,'$.run_id') run_id, json_extract(json,'$.origin') "
                "origin, json_extract(json,'$.outcome') outcome, "
                "json_extract(json,'$.unspeakable') unspeakable, "
                "json_extract(json,'$.withheld_run_id') wid, "
                "json_extract(json,'$.withheld_reason') wreason from ledger where "
                "source = 'social' and json_extract(json,'$.event') = 'social.l4' and "
                f"ts >= '{since}' and json_extract(json,'$.run_id') is not null")
    by_run = {r["run_id"]: r for r in l4rows}
    by_withheld = {r["wid"]: r for r in l4rows if r.get("wid")}
    out = []
    for t in turns:
        if int(t["turn"]) in old_turns or not is_line(str(t["text"])):
            continue
        run = t["run_id"]
        agenda = str((submits.get(run) or {}).get("agenda_id") or "")
        origin = agenda.split(":", 1)[0] if agenda else ""
        row = by_run.get(run)
        reason = None
        if row is not None:
            origin = row.get("origin") or origin
            reason = row.get("unspeakable")
        elif run in by_withheld:
            reason = by_withheld[run].get("wreason")
            origin = by_withheld[run].get("origin") or origin
        if origin == "afterthought":
            continue
        frame = frame_text((frames.get(run) or {}).get("tail"))
        truth, known = truth_of(str(t["text"]))
        mine = LIVE_TRUTH.get(int(t["turn"]))
        out.append({
            "id": f"live-{t['turn']}", "source": "live", "turn": int(t["turn"]),
            "run_id": run, "ts": t["ts"], "origin": origin, "line": t["text"],
            "note": note_of(frame), "grounds": listed(frame, TEXT_HEADS[0]),
            "knows": listed(frame, TEXT_HEADS[1]), "followup": origin == "followup",
            "news": origin == "feed",
            "truth": truth or (mine[0] if mine else None),
            "truth_why": (known or (mine[1] if mine else None)),
            "known_fault": known, "live_outcome": t["speech_outcome"],
            "live_reason": reason,
            "frame": (f"gx10-1 ledger {frames[run]['id']} $.tail (cut)"
                      if run in frames else None)})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--old", required=True, help="the 12-02 build's bench/769/inputs.jsonl")
    ap.add_argument("--since", default="2026-12-03")
    args = ap.parse_args()
    old = [json.loads(x) for x in open(args.old, encoding="utf-8") if x.strip()]
    for r in old:
        r.setdefault("ts", None)
        r.setdefault("truth_why", r.get("known_fault") or (
            "767's read: a wrong refusal" if r.get("truth") == "ok" else None))
        r.setdefault("live_outcome", None)
    old_turns = {int(r["turn"]) for r in old if r.get("turn")}
    rows = old + live(args.since, old_turns)
    kruder = [r for r in rows if r.get("turn") == KRUDER_TURN]
    assert len(kruder) == 1 and kruder[0]["line"].strip() == KRUDER, "the Kruder line"
    kruder[0]["guard"] = True
    with open(args.out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["source"]] = counts.get(r["source"], 0) + 1
    print(json.dumps({"lines": len(rows), "by_source": counts,
                      "truth": sum(1 for r in rows if r.get("truth"))}), file=sys.stderr)


if __name__ == "__main__":
    main()
