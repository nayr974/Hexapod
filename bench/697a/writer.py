"""BRIEF 697 A (3): the page writer replayed, old prompt and new, on what it was
given on the replay days. Uncollected (bench/); a model call, Tier A at
priority 2 by the bench route (`ssh ryan@192.168.88.1 curl` to its loopback
port, tests/bench645/arms.py's), nothing written on gx10-1.

For each page whose gap minted a name on the replay days: the page's members
as filed by that gap's mint (`filed_at`), with no card yet (so the two prompts
see the same input and neither sees today's card), resolved by THIS tree's
`page_cards.rows_shown` over a scratch store seeded from the read-only pull
(`members.json`: the members' state, turn and ledger rows; `pull697.json.gz`:
mind.goals, mind.people). `card_messages` with `SYSTEM` (new) and with the
two lines it replaced (old), each sent once. Each gap minted that day is
matched to the new reply's missing or unsure line sharing most words.

Usage: writer.py PULL.json.gz MEMBERS.json ITEMS.tsv SCRATCH.db OUT.jsonl
                 --port P --model NAME [--dry]
"""
import argparse
import csv
import datetime as dt
import gzip
import json
import re
import subprocess
import zoneinfo

from brain.store import Store

from mind import page_cards, pages

TZ = zoneinfo.ZoneInfo("America/Vancouver")
DAYS = ("2026-11-25", "2026-11-26", "2026-11-27")
NEW_LINES = (
    f"missing: at most {page_cards.MISSING_MAX} things not known yet, each written as ONE "
    "plain question you could ask him, naming what it is about (\"Which shop "
    "did the blue mug come from?\"), never as a statement of what is not known.\n"
    "unsure: where two rows disagree, one line citing both, written as the one "
    "question to him that would settle it. Do not choose.\n")
OLD_LINES = (f"missing: at most {page_cards.MISSING_MAX} plain lines of what is not known yet.\n"
             "unsure: where two rows disagree, one line citing both. Do not choose.\n")
assert NEW_LINES in page_cards.SYSTEM
OLD_SYSTEM = page_cards.SYSTEM.replace(NEW_LINES, OLD_LINES)
CARD_FIELDS = ("gist", "gist_from", "summary", "summary_from", "known", "missing", "unsure",
               "earlier", "open", "doing", "short", "stale", "digests", "links", "proposals")


def robot_day(iso: str) -> str:
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ)
    return (t - dt.timedelta(hours=4)).date().isoformat()


def words(s: str) -> set[str]:
    return set(re.findall(r"[a-z]{4,}", s.lower()))


def tier_a(messages, schema, max_tokens, *, port, model, dry):
    body = {"model": model, "messages": messages, "priority": 2,
            "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": max_tokens,
            "temperature": 0.0, "user": "bench-697a-writer",
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "page_card", "schema": schema, "strict": True}}}
    if dry:
        return {"missing": ["dry"], "unsure": []}
    remote = (f"curl -sS -m 240 -H 'Content-Type: application/json' -H 'Expect:' "
              f"--data-binary @- http://127.0.0.1:{int(port)}/v1/chat/completions")
    got = subprocess.run(["ssh", "ryan@192.168.88.1", remote], input=json.dumps(body),
                         capture_output=True, text=True, timeout=300)
    reply = json.loads(got.stdout)
    return json.loads(reply["choices"][0]["message"]["content"])


def main() -> None:
    ap = argparse.ArgumentParser()
    for a in ("pull", "members", "items", "db", "out"):
        ap.add_argument(a)
    ap.add_argument("--port", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    pull = json.load(gzip.open(a.pull))
    mem = json.load(open(a.members))
    cur = pull["curiosity"]
    by_name = {str(v["json"].get("name")): v["json"] for v in pull["pages"].values()}
    gaps = {}
    for r in csv.DictReader(open(a.items), delimiter="\t"):
        if r["minting_faculty"] != "page cards" or robot_day(r["minted_utc"]) not in DAYS:
            continue
        row = (cur.get(r["record"]) or {}).get("json") or {}
        q = str(row.get("question") or r["name"])
        m = re.match(r"^(To ask him about|About) (.*?): (.*)$", q)
        gaps.setdefault(m.group(2), []).append({"question": q, "line": m.group(3),
                                                "minted": r["minted_utc"]})
    with Store.open(a.db) as store:
        for k, _ts, _up, _w, j in mem["state"]:
            store.set("state", k, {"json": json.loads(j)}, writer="bench-697a")
        for k in ("mind.goals", "mind.people"):
            store.set("state", k, {"json": pull["single"][k]["json"]}, writer="bench-697a")
        cols = mem["turn_cols"]
        out = open(a.out, "w")
        import sqlite3
        c = sqlite3.connect(a.db)
        c.executemany(f"INSERT OR REPLACE INTO turns ({','.join(cols)}) VALUES "
                      f"({','.join('?' * len(cols))})", [tuple(t) for t in mem["turns"]])
        c.executemany("INSERT OR IGNORE INTO ledger (id, ts, writer, source, json) "
                      "VALUES (?,?,?,?,?)", [tuple(x) for x in mem["ledger"]])
        c.commit()
        c.close()
        for name, rows in gaps.items():
            stored = by_name[name]
            mint = min(g["minted"] for g in rows)
            page = pages.empty_page(stored["id"], name=stored["name"], kind=stored["kind"])
            page["names"] = list(stored.get("names") or [])
            page["members"] = [m for m in stored["members"]
                               if str(m.get("filed_at") or "") <= mint]
            for f in CARD_FIELDS:
                if f in page and isinstance(page[f], list):
                    page[f] = []
            shown = page_cards.rows_shown(store, page, day=robot_day(mint))
            msgs = page_cards.card_messages(page, shown, [])
            old_msgs = [{"role": "system", "content": OLD_SYSTEM}, msgs[1]]
            schema = page_cards.schema_for(page)
            ceiling = page_cards.card_ceiling(page, sent=len(shown))
            new = tier_a(msgs, schema, ceiling, port=a.port, model=a.model, dry=a.dry)
            old = tier_a(old_msgs, schema, ceiling, port=a.port, model=a.model, dry=a.dry)
            lines_new = [*(new.get("missing") or []),
                         *(u.get("text") for u in new.get("unsure") or [])]
            for g in rows:
                best = max(lines_new, key=lambda s: len(words(s) & words(g["line"])),
                           default="")
                out.write(json.dumps({
                    "page": name, "minted": g["minted"], "members_shown": len(shown),
                    "old_question": g["question"], "old_line": g["line"],
                    "new_gap": best, "new_missing": new.get("missing"),
                    "new_unsure": new.get("unsure"), "old_missing": old.get("missing"),
                    "old_unsure": old.get("unsure")}) + "\n")
        out.close()


if __name__ == "__main__":
    main()
