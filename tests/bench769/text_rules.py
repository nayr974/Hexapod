"""BRIEF 769's bench, the text side: the line checks as they stand on main
before 769, on each gathered line. Pure, offline but for 715's search.

The rules are imported from an exported tree (`--tree`, a `git archive` of
the text-rules commit; `run.py` makes it, default origin/main 8af2bf3f2),
never from this one. For each line, in the precheck's order then the hold's:
overheard wording (758), the recount's search (715, over the live store read
`?mode=ro` on gx10-1, each search bounded to turns before the line's own
time), the follow-up question's premise (730), the premise loop on
`_ABOUT_HIM_RE` with its own-seeing, habit and subject rules (741, 764 (1),
767), the day, the point, the news line; then the bound and `unspeakable`
(tags, thinking, narration, the third person, the item). The first reason
refuses, as live (`reason`); `kept` is the first reason among the checks 769
keeps as code (overheard, day, point, news, overlong, tags, thinking,
narration), which run before the verdict.

    python -I tests/bench769/text_rules.py --tree DIR INPUTS OUT [--no-store]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import Any

GX10_1 = "ryan@192.168.88.1"
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
#: The reasons 769 keeps as code, ahead of the verdict.
KEPT = frozenset({"overheard_as_said", "wrong_day", "no_question_or_point",
                  "news_beyond_its_note", "overlong", "tag_alone", "thinking", "narration"})


def _nothing(*_a: Any, **_k: Any) -> str:
    return ""


class LiveTurns:
    """A store with `read_sql` alone, for `recount._candidates`: each query
    runs on gx10-1 against the live store opened `?mode=ro`, bounded to turns
    before `until` (the line's own time)."""

    def __init__(self, until: str | None) -> None:
        self.until = until
        self.calls = 0

    def read_sql(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        if self.until:
            sql = sql.replace("AND t.session_id = ?",
                              f"AND t.ts < '{self.until}' AND t.session_id = ?", 1)
        lits = []
        for p in params:
            lits.append(str(int(p)) if isinstance(p, int) else
                        "'" + str(p).replace("'", "''") + "'")
        parts = sql.split("?")
        assert len(parts) == len(lits) + 1, sql
        full = parts[0] + "".join(lit + rest for lit, rest in zip(lits, parts[1:], strict=True))
        self.calls += 1
        got = subprocess.run(["ssh", "-o", "BatchMode=yes", GX10_1, f"sqlite3 -json '{DB}'"],
                             input=full + ";\n", capture_output=True, text=True,
                             timeout=120, check=True).stdout
        return json.loads(got) if got.strip() else []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs")
    ap.add_argument("out")
    ap.add_argument("--tree", required=True)
    ap.add_argument("--no-store", action="store_true", help="skip 715's live search")
    args = ap.parse_args()
    for src in ("perception/src", "body/src", "mind/src", "brain/src"):
        sys.path.insert(0, f"{args.tree}/{src}")
    from brain.social import l4

    out = []
    searches = 0
    for raw in open(args.inputs, encoding="utf-8"):
        r = json.loads(raw)
        line, note = r["line"], r.get("note") or ""
        lines = [*r.get("grounds", []), *r.get("knows", [])]
        grounds = r["grounds"] if r.get("followup") else None
        held = r.get("held") if r.get("held") is not None else l4.held_lines(lines)
        heard = l4.heard_lines(lines)
        alone = l4.overheard_alone(r.get("grounds", []))
        store = None if args.no_store else LiveTurns(r.get("ts"))
        kind = l4.remark_verdict(line)[0]
        checks = [
            ("overheard_said", l4.overheard_said, (line, heard, held), {"alone": alone}),
            ("unsupported_recount", l4.unsupported_recount, (store, line, grounds), {}),
            ("unfounded_question", l4.unfounded_question, (line, grounds), {}),
            ("unfounded_premise", l4.unfounded_premise,
             (line, None if r.get("news") or r.get("origin") == "ritual" else held),
             {"note": note, "seen": l4.seen_lines(lines)}),
            ("wrong_day", l4.wrong_day, (line, grounds, note), {}),
            ("empty_line", l4.empty_line, (line, grounds), {}),
            ("news_line", l4.news_line if r.get("news") else _nothing, (line, note), {}),
            ("overlong", (lambda *_a: "overlong" if kind == "overlong" else ""), (), {}),
            ("unspeakable", l4.unspeakable, (line,),
             {"subject": note, "note": note, "who": "id:Ryan",
              "greeting": r.get("origin") == "ritual"}),
        ]
        reasons = {}
        for name, check, pos, kw in checks:
            try:
                reasons[name] = check(*pos, **kw) or ""
            except Exception as exc:  # noqa: BLE001 - a rule that cannot run is shown
                reasons[name] = f"error: {type(exc).__name__}"
        if store is not None:
            searches += store.calls
        found = [v for v in reasons.values() if v and not v.startswith("error")]
        first = found[0] if found else ""
        kept = next((v for v in found if v in KEPT), "")
        out.append({"id": r["id"], "refused": bool(first), "reason": first,
                    "kept": kept, "by_check": reasons})
    with open(args.out, "w", encoding="utf-8") as fh:
        for x in out:
            fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(json.dumps({"lines": len(out), "refused": sum(x["refused"] for x in out),
                      "live_searches": searches}), file=sys.stderr)


if __name__ == "__main__":
    main()
