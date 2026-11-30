"""Brief 710b: Parakeet TDT 0.6b v2 beside v3 on the onset ring's clips.

Every clip in the ring (`BRAIN_VOICE_CLIP_DIR` on gx10-1, the exact bytes the
gateway sent the second listen) is sent ONCE to each of two bench servers --
the same NeMo-Speech.cpp 0.1.0 binary, one loading v2 and one loading the
live v3 GGUF -- through the gateway's own `second_pass._post`, in alternating
order per clip, and timed the way `second_pass.transcribe` times it (wall
clock around the post). The 250 ms deadline is the live
`BRAIN_VOICE_SECOND_PASS_DEADLINE_MS`.

Beside each clip: the first listen's text (the brain's `voice: turn ended`
line for that capture), the text the live turn stored (`turns.text`, the
live v3 answer whenever `stt_source` is `second_pass`), and whether 710's
guard (`second_pass.non_latin_letters`) would refuse each answer.

Inputs are read-only copies taken from gx10-1 (`mode=ro` store, the log
lines, the clip ring); nothing here touches a live unit. Usage:

    python bench/710b/bench_710b.py CLIPS MARKS.json TURNS.json TURN_ENDED.log \
        V2_URL V3_URL OUT.jsonl
"""

from __future__ import annotations

import bisect
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

from brain.gateway_voice import second_pass as sp

DEADLINE_MS = 250.0
_LOG_RE = re.compile(
    r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) .*voice: turn ended \([^)]*\): (.*)$")


def _epoch(iso: str) -> float:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    return s


def load_first_listen(path: Path) -> tuple[list[float], list[str]]:
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        m = _LOG_RE.match(line)
        if not m:
            continue
        t = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=dt.UTC).timestamp() + int(m.group(2)) / 1000.0
        rows.append((t, _unquote(m.group(3))))
    rows.sort()
    return [r[0] for r in rows], [r[1] for r in rows]


def main(argv: list[str]) -> int:
    clips, marks_p, turns_p, log_p, v2_url, v3_url, out_p = argv[1:8]
    marks = {}
    for r in json.loads(Path(marks_p).read_text()):
        j = json.loads(r["json"])
        j["_ts"] = r["ts"]
        marks[Path(j["clip_path"]).name] = j
    turns = [t for t in json.loads(Path(turns_p).read_text())
             if t["session_id"] == "reachy"]
    turns.sort(key=lambda t: t["ts"])
    turn_ts = [_epoch(t["ts"]) for t in turns]
    fl_ts, fl_text = load_first_listen(Path(log_p))

    names = sorted(p.name for p in Path(clips).glob("*.wav"))
    # One warm request each, not counted: the live unit is warm.
    first = (Path(clips) / names[0]).read_bytes()[44:]
    for url in (v2_url, v3_url):
        sp._post(url, first, None, 5.0, "parakeet-tdt")

    with open(out_p, "w") as out:
        for i, name in enumerate(names):
            pcm = (Path(clips) / name).read_bytes()[44:]
            m = marks.get(name)
            row: dict = {"clip": name, "audio_s": round(len(pcm) / 32000.0, 3)}
            order = [("v2", v2_url), ("v3", v3_url)]
            if i % 2:
                order.reverse()
            for tag, url in order:
                t0 = time.monotonic()
                try:
                    text = sp._post(url, pcm, None, 5.0, "parakeet-tdt")
                    err = None
                except Exception as e:  # noqa: BLE001 - a bench row says so
                    text, err = None, f"{type(e).__name__}: {e}"
                ms = (time.monotonic() - t0) * 1000.0
                row[f"{tag}_ms"] = round(ms, 1)
                row[f"{tag}_text"] = text
                row[f"{tag}_err"] = err
                row[f"{tag}_non_latin"] = sp.non_latin_letters(text or "")
            if m is not None:
                mt = _epoch(m["_ts"])
                row["live_stt_source"] = m.get("stt_source")
                row["live_second_pass_ms"] = m.get("second_pass_ms")
                row["streaming_chars"] = m.get("streaming_chars")
                row["second_pass_chars"] = m.get("second_pass_chars")
                # The first listen: the last `turn ended` line at or before
                # the marks row, within 3 s, checked on its length.
                k = bisect.bisect_right(fl_ts, mt) - 1
                if k >= 0 and mt - fl_ts[k] <= 3.0:
                    row["first_listen"] = fl_text[k]
                    row["first_listen_len_ok"] = (
                        len(fl_text[k]) == m.get("streaming_chars"))
                # The stored text: the first `turns` row after the marks row,
                # within 1.5 s; its length is checked against the row.
                j = bisect.bisect_left(turn_ts, mt)
                if j < len(turns) and turn_ts[j] - mt <= 1.5:
                    row["stored_text"] = turns[j]["text"]
                    row["stored_source"] = turns[j]["source"]
                    want = (m.get("second_pass_chars")
                            if m.get("stt_source") == "second_pass"
                            else m.get("streaming_chars"))
                    row["stored_len_ok"] = len(turns[j]["text"] or "") == want
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
