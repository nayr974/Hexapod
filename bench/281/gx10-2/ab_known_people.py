#!/usr/bin/env python3
"""281 step 3: ten misheard turns, with the known-people block and without it.

Written on gx10-2, **run on gx10-1**: the reply engine is Tier A and gx10-2's
Tier B is a different model (the brief's 2026-10-25 amendment), so a reading
taken here would be a reading of another model.

WHY THIS TALKS TO THE ENGINE AND NOT TO THE BRAIN'S `/robot` SOCKET
-------------------------------------------------------------------
The brief asks for the two conditions INTERLEAVED. A live brain holds one
prelude: it is sealed at boot by the aligner and rebuilt at 04:00, so the only
way to interleave on that socket is to restart the brain between every turn,
which is forty ordered restarts of the robot and a different experiment
(it would also measure the restart, not the block). So this builds BOTH
prompts here, from the SAME production renderer, with ONE argument different:

    control    = render_prelude(..., known_people=None)
    treatment  = render_prelude(..., known_people=<the live rows>)

That is exactly the difference 281 ships -- `prelude_for_store` passes
`_known_people_rows(store)` where it used to pass nothing -- so the control is
the prompt the robot serves TODAY and the treatment is the prompt it serves
after the publish, rendered by the code that will render them.

WHAT IT IS NOT
--------------
It is not the whole turn context: the per-turn tail (the room model, the
transcript, the memory the live store adds at the turn) is not reconstructed
here, so this measures the PREFIX difference on the reply, not end-to-end
behaviour on a live turn. Say so in the results; do not let the table imply
otherwise. The live read of the real thing is Ryan's next misheard turn.

SAFETY
------
- Read-only on the store (`mode=ro`), and it never opens the robot's session:
  it does not connect to the brain at all.
- The engine URL and any key are read from `~/.config/hexapod/brain.env` by a
  non-executing line parser. **No secret is printed, and none is passed on a
  command line.** The URL is printed; a key is never printed, not even masked
  beyond the word `set`.
- It refuses to run a transcript whose `name` is not in the live roster, so a
  name that was invented rather than read cannot reach a reading.

    uv run python bench/281/gx10-2/ab_known_people.py --out bench/281/gx10-1/

Needs `httpx` (the brain's own dependency) and the repo on `PYTHONPATH`.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys
import time

NL = chr(10)

ENV_FILE = "~/.config/hexapod/brain.env"
STORE = "~/.local/share/hexapod/hexapod.db"

#: One sampling setting, stated rather than defaulted, because a reply that
#: names a person at temperature 0.7 and not at 0.0 is a reading of the
#: sampler. Greedy, so the only thing that varies between the two arms of a
#: pair is the prefix.
TEMPERATURE = 0.0
MAX_TOKENS = 120


def assert_imports_are_this_tree(*modules: object) -> list[str]:
    """Every module whose code decides a number resolves under THIS tree.

    **THE EXPORT IS NOT THE INSTRUMENT** (gx10-1, 2026-10-25, answering 281's
    own fault). A `PYTHONPATH` with three of the four src dirs fails loudly
    only when the missing dir holds a NEW module; otherwise the import
    silently resolves to the main checkout and the run goes green. The same
    hole opens when the export is set in a shell and absent from the
    subprocess that actually runs. So the check is made HERE, against
    `__file__`, at the moment of use -- not in a wrapper, and not by trusting
    the environment variable that was supposed to arrange it.

    Only the modules this client imports are asserted. Asserting `body` here
    would be theatre: nothing on this path imports it, so its location says
    nothing about this reading.

    The root is derived from this file's own location, the way
    `tools/four_gates.sh`, `tools/window_receipt.sh` and
    `tools/arm_watcher.sh` each derive theirs, so a copy of this script in
    another tree checks THAT tree.
    """
    root = pathlib.Path(__file__).resolve().parents[3]
    lines, wrong = [], []
    for module in modules:
        where = pathlib.Path(getattr(module, "__file__", "") or "?").resolve()
        inside = root in where.parents
        lines.append(f"  {'ok ' if inside else 'NO '} {module.__name__} -> {where}")
        if not inside:
            wrong.append(module.__name__)
    print(f"import sites, against {root}:")
    print(NL.join(lines))
    if wrong:
        print(f"REFUSED: {len(wrong)} of {len(modules)} module(s) resolve OUTSIDE "
              f"this tree ({', '.join(wrong)}). The reading would be of other "
              f"code. Export PYTHONPATH over brain/src, perception/src, "
              f"mind/src and body/src of THIS tree and run again.")
        raise SystemExit(2)
    return lines


def env_value(env_file: str, key: str) -> str:
    """One name out of an env file, WITHOUT sourcing it. Never prints."""
    path = pathlib.Path(env_file).expanduser()
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _state_row(store: str, key: str) -> dict:
    db = sqlite3.connect(f"file:{pathlib.Path(store).expanduser()}?mode=ro", uri=True)
    try:
        row = db.execute("select json from state where key=?", (key,)).fetchone()
    finally:
        db.close()
    return (json.loads(row[0]) if row else {}) or {}


def live_people(store: str) -> dict:
    """`state.mind.people`'s own `people` member, read-only."""
    people = _state_row(store, "mind.people").get("people")
    return people if isinstance(people, dict) else {}


def live_day(store: str) -> tuple[object, object]:
    """The service day and session id the 04:00 boundary wrote.

    The same two `prelude_for_store` reads, and for its reason: the prompt
    must name the day the boundary actually opened, not one re-derived from a
    clock that has moved since. A store with no boundary falls back the way
    production does.
    """
    import datetime as _dt

    from brain.store.boundary import service_day as _service_day

    record = _state_row(store, "day_boundary")
    day, session_id = _service_day(None), record.get("session_id")
    try:
        day = _dt.date.fromisoformat(str(record["service_day"]))
    except (KeyError, TypeError, ValueError):
        pass
    return day, session_id


def names_in(people: dict) -> set[str]:
    out = set()
    for slug, rec in people.items():
        display = (rec or {}).get("display") if isinstance(rec, dict) else None
        out.add(str(display or slug).strip().lower())
    return out


def mentions(reply: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", reply, re.IGNORECASE) is not None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcripts",
                    default=str(pathlib.Path(__file__).with_name("transcripts.json")))
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--memory-root", default="")
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--out", default="")
    ap.add_argument("--timeout", type=float, default=120.0)
    a = ap.parse_args()

    import httpx
    from brain.context import blocks as _blocks
    from brain.context import prelude as _prelude
    from brain.store import boundary as _boundary
    from brain.context.prelude import render_prelude

    #: Before anything is read or sent. The three modules below are the ones
    #: whose code decides the prompt and therefore the numbers.
    assert_imports_are_this_tree(_prelude, _blocks, _boundary)

    rows = json.loads(pathlib.Path(a.transcripts).read_text())["rows"]
    people = live_people(a.store)
    roster = names_in(people)
    missing = sorted({r["name"] for r in rows if r["name"].lower() not in roster})
    if missing:
        print(f"REFUSED: {len(missing)} transcript name(s) are not in the live "
              f"roster of {len(people)} records. A name that was not read "
              f"cannot be benched. Fix the transcripts, do not relax this.")
        print(f"  not in roster: {', '.join(missing)}")
        return 2

    memory_root = a.memory_root or None
    if memory_root is None:
        from brain.context.prelude import default_memory_root
        memory_root = default_memory_root(str(pathlib.Path(a.store).expanduser()))
    day, session_id = live_day(a.store)
    control = render_prelude(memory_root, service_day=day, session_id=session_id,
                             known_people=None)
    treatment = render_prelude(memory_root, service_day=day, session_id=session_id,
                               known_people=people)
    print(f"# 281 step 3  {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"roster: {len(people)} records; transcripts: {len(rows)}; "
          f"repeats: {a.repeats}; service day {day}")
    print(f"prelude tokens: control {control.tokens}  treatment {treatment.tokens}  "
          f"delta {treatment.tokens - control.tokens}")
    #: THE BLOCK AS RENDERED ON THE LIVE STORE, which step 4 of the brief asks
    #: results to carry and which gx10-2 cannot produce: it has no store and
    #: must never have one. This is the one place the live names are printed,
    #: deliberately -- the names ARE the block, and a count of them would not
    #: show what the model is handed. It lands in this run's log under
    #: bench/281/gx10-1/, not in a message.
    from brain.context.blocks import render_known_people
    print("--- the block, on the live store -------------------------------")
    print(render_known_people(people))
    print("----------------------------------------------------------------")

    url = env_value(a.env_file, "BRAIN_TIER_A_URL").rstrip("/")
    key = env_value(a.env_file, "BRAIN_TIER_A_KEY")
    if not url:
        print("REFUSED: BRAIN_TIER_A_URL is not in the env file.")
        return 2
    print(f"engine: {url}   key: {'set' if key else 'none'}")
    headers = {"Authorization": f"Bearer {key}"} if key else {}

    with httpx.Client(timeout=a.timeout, headers=headers) as http:
        served = http.get(f"{url}/v1/models").json()
        model = (served.get("data") or [{}])[0].get("id")
        print(f"served model: {model!r}  (read from the engine, not assumed)")

        results = []
        for rep in range(a.repeats):
            for row in rows:
                #: THE ORDER FLIPS WITH THE REPEAT. Repeat 0 sends control
                #: first, repeat 1 treatment first, so "the second reply of a
                #: pair" is not always the same condition. With n this small a
                #: position effect would otherwise be indistinguishable from
                #: the block.
                order = ["control", "treatment"]
                if rep % 2:
                    order.reverse()
                for arm in order:
                    prelude = control if arm == "control" else treatment
                    t0 = time.monotonic()
                    resp = http.post(f"{url}/v1/chat/completions", json={
                        "model": model,
                        "temperature": TEMPERATURE,
                        "max_tokens": MAX_TOKENS,
                        "messages": [{"role": "system", "content": prelude.text},
                                     {"role": "user", "content": row["heard"]}],
                    })
                    resp.raise_for_status()
                    body = resp.json()
                    reply = (body["choices"][0]["message"].get("content") or "").strip()
                    rec = {
                        "rep": rep, "id": row["id"], "arm": arm,
                        "heard": row["heard"], "name": row["name"],
                        "names_the_person": mentions(reply, row["name"]),
                        "echoes_the_mishearing": mentions(reply, row["wrong_token"]),
                        "ms": round((time.monotonic() - t0) * 1000),
                        "usage": body.get("usage"),
                        "reply": reply,
                    }
                    results.append(rec)
                    print(f"  rep{rep} {row['id']} {arm:9s} "
                          f"named={'Y' if rec['names_the_person'] else '.'} "
                          f"echo={'Y' if rec['echoes_the_mishearing'] else '.'} "
                          f"{rec['ms']:5d}ms  {reply[:70]!r}")

    def tally(arm: str) -> tuple[int, int]:
        got = [r for r in results if r["arm"] == arm]
        return sum(1 for r in got if r["names_the_person"]), len(got)

    c_hit, c_n = tally("control")
    t_hit, t_n = tally("treatment")
    print(f"\nNAMED THE PERSON: control {c_hit}/{c_n}   treatment {t_hit}/{t_n}"
          f"   difference {t_hit - c_hit:+d} of {c_n}")
    print("n is small and these are written substitutions, not sampled ones: "
          "this is a difference against the interleaved control, not a rate.")

    if a.out:
        out = pathlib.Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"ab-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
        path.write_text(json.dumps({
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "model": model, "temperature": TEMPERATURE,
            "roster_records": len(people), "service_day": str(day),
            "prelude_tokens": {"control": control.tokens,
                               "treatment": treatment.tokens},
            "named": {"control": [c_hit, c_n], "treatment": [t_hit, t_n]},
            "results": results,
        }, indent=1))
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
