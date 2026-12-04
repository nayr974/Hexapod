#!/usr/bin/env python3
"""BRIEF 787 part 1: the vision bake-off harness, scored on his own labels.

Decisions 348 and 351; `docs/architecture/personality.md` section 2.2. He ruled
a bake-off on this hardware scored on his labels (780's yardstick); this is the
harness every arm of it runs through. It builds and scores; it chooses no model
and changes nothing the robot runs.

THE READS ARE TWO ROWS (and the files they name). The frozen sample is the one
`state` row `yardstick.sample` (`SAMPLE_SQL`); his labels are the `ledger` rows
`source: console`, event `yardstick.label` (`LABELS_SQL`), a clip's NEWEST row
its label. Nothing else in the store is read, and the store is opened
read-only (`benchguard.DB_URI`, the one copy). Before he freezes, `--unscored`
runs an arm on 781's kept items from their sidecars (`scenes.jsonl`) instead,
every row marked `scored: false`, written to `<arm>.unscored.jsonl`, and never
scored.

THE FRAMES STAY WHERE THEY ARE. The harness runs on gx10-1 and reads the
sample's hard links under `~/bench-archive/perception/yardstick/<day>/` into
memory; an arm on gx10-2 is sent them over the LAN in its request, and nothing
is written to disk there. No frame, crop or image is written by this harness:
a raw row holds ids and text only (`ROW_FIELDS`), whatever else an arm returns
is dropped.

ONE ARM, EVERY ITEM, ONE LINE EACH. `run --arm NAME` runs that arm over every
item in the sample's order and appends one JSON line per item to
`<raw>/<arm>.jsonl`: the arm's answers to the page's own questions (people
0/1/2+, doing from the gist's list, free/partly/occupied, and for a scene item
a description), `wall_s` from the frames in hand to the answer, the tokens the
arm reports, and `error`. An arm that raises on an item is that item's row
(`error: "Type: text"`), never a crash; a frame missing on disk is too, and
that item is not sent. A rerun resumes after the items already written.

THE BENCH GUARD. A `live` arm (one that sends to an engine) runs only under
`benchguard.start()`: refused while his last voice turn is under 600 s old,
stopped at his speech onset (the arm's requests go through `guard.urlopen`,
which the guard shuts). A stopped item writes no row; the harness then waits,
re-running the start check every `RESUME_POLL_S`, until he is quiet again, and
RESUMES at that item under a fresh guard (bounded by `--resume-max-s`, which
keeps an orphaned run from waiting forever; its rows stand and a rerun
resumes). On gx10-1 the watch runs locally (`--watch local`, the default: the
guard's own script, the store and the onset file on this box).

THE SCORE. `score` puts each arm's closed answers (people, doing,
interruptible) against his labels, overall and per stratum (the sample's own
strata per item), every cell `right/n`, a percentage only beside its n. A
skipped label is left out; an errored row counts in n and is shown as an
error. Descriptions are NOT scored.

THE BLIND PAIRS. `pairs --current A0` ranks the other arms by the closed
questions, takes the best two, and for each pairs its description with the
current path's on every scene item both described: `pairs.jsonl` holds the
clip id and the two descriptions, the order within a pair and across pairs
shuffled, and no arm name; `pairs_key.json` alone says which arm is which side.
The page on which he picks the better is not built here.

Usage (on gx10-1):
  tools/bakeoff.py run --arm recorded [--raw bench/787/raw] [--unscored]
  tools/bakeoff.py score [--raw bench/787/raw]
  tools/bakeoff.py pairs --current A0 [--raw bench/787/raw]

Arms are registered in `ARMS` (name -> class with `name`, `live`, and
`answer(item, frames, guard) -> dict`). Part 1 registers `recorded`: the
answer each item's reader gave at the time, from the sample's first candidate,
which sends nothing anywhere. Part 2's arms are added beside it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import random
import re
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import benchguard  # noqa: E402

#: The store, read-only: the guard's URI, so there is one copy.
STORE_URI = benchguard.DB_URI

#: The rows, mirrored from `brain.console.yardstick` (held equal by test_787;
#: this file is stdlib only so it runs as `python3 -I` on gx10-1).
SAMPLE_KEY = "yardstick.sample"
LABEL_EVENT = "yardstick.label"
LABEL_SOURCE = "console"
SAMPLE_SQL = f"select json from state where key = '{SAMPLE_KEY}'"
LABELS_SQL = (f"select id, ts, json from ledger where source = '{LABEL_SOURCE}' "
              f"and json_extract(json, '$.event') = '{LABEL_EVENT}' order by id")

YARDSTICK_DEFAULT_DIR = "~/bench-archive/perception/yardstick"
SCENES_DEFAULT_DIR = "~/bench-archive/perception/scenes"
SIDECAR = "scenes.jsonl"
KIND_CLIP, KIND_GIST = "clip", "gist"
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FILE = re.compile(r"^[A-Za-z0-9_.-]{1,96}\.jpg$")

#: The page's questions and their answers.
GIST_ACTIVITIES: tuple[str, ...] = (
    "idle", "desk", "eating", "talking", "moving", "resting", "unknown")
PEOPLE_ANSWERS: tuple[str, ...] = ("0", "1", "2+")
DOING_ANSWERS: tuple[str, ...] = tuple(a for a in GIST_ACTIVITIES if a != "unknown") + (
    "other",)
INTERRUPTIBLE_ANSWERS: tuple[str, ...] = ("free", "partly", "occupied")
CLOSED: tuple[str, ...] = ("people", "doing", "interruptible")

#: One raw line: ids and text only.
ROW_FIELDS = frozenset({"arm", "clip", "kind", "scored", "people", "doing", "interruptible",
                        "description", "wall_s", "tokens", "error", "at"})
TEXT_MAX = 2000
ERROR_MAX = 300

DEFAULT_RAW = REPO / "bench/787/raw"
PAIRS_FILE = "pairs.jsonl"
PAIRS_KEY_FILE = "pairs_key.json"
SCORE_FILE = "score.json"

#: The resume's start check cadence, and its bound (an orphaned run ends; its
#: rows stand and a rerun resumes). Neither is an uptime rule.
RESUME_POLL_S = 60.0
RESUME_MAX_S = 6 * 3600.0


def utc(at: float | None = None) -> str:
    return dt.datetime.fromtimestamp(time.time() if at is None else at, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


# ------------------------------------------------------------------ the reads

def open_store(uri: str = STORE_URI) -> sqlite3.Connection:
    """The store, read-only; a URI that does not say so is refused."""
    if "mode=ro" not in uri:
        raise ValueError(f"the store is opened read-only only (got {uri!r})")
    return sqlite3.connect(uri, uri=True)


def read_sample(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(SAMPLE_SQL).fetchone()
    if row is None:
        return None
    body = json.loads(row[0])
    return body if isinstance(body, dict) else None


def read_labels(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Each clip's newest label row."""
    out: dict[str, dict[str, Any]] = {}
    for rid, ts, raw in conn.execute(LABELS_SQL):
        try:
            body = json.loads(raw)
        except ValueError:
            continue
        if isinstance(body, dict) and isinstance(body.get("clip"), str):
            out[body["clip"]] = {**body, "row": int(rid), "ts": ts}
    return out


def load_items(conn: sqlite3.Connection, *, linked: pathlib.Path) -> list[dict[str, Any]]:
    """The frozen sample's items in its order, each with its hard links' paths."""
    sample = read_sample(conn)
    if sample is None:
        raise SystemExit("REFUSED: the yardstick sample is not frozen yet; "
                         "run with --unscored on 781's kept items, or wait for his freeze")
    items = []
    for cid in sample.get("clip_ids") or ():
        held = (sample.get("clips") or {}).get(cid) or {}
        files = [str(f) for f in held.get("files") or ()]
        items.append({"clip": cid, "kind": held.get("kind"), "day": held.get("day"),
                      "files": files,
                      "paths": [str(linked / str(held.get("day")) / pathlib.PurePath(f).name)
                                for f in files],
                      "strata": held.get("strata") or {},
                      "candidate": held.get("candidate") or {}, "scored": True})
    return items


def _candidate(kind: str, reading: Mapping[str, Any], names: Any) -> dict[str, Any]:
    """780's first candidate, from a sidecar line's reading."""
    out: dict[str, Any] = {"names": list(names) if isinstance(names, list) else None}
    if kind == KIND_CLIP:
        out.update({"description": reading.get("description"),
                    "speech_stopped": reading.get("speech_stopped")})
    else:
        out.update({k: reading.get(k) for k in ("count", "activity", "interruptible", "text")})
    return out


def load_unscored(root: pathlib.Path) -> list[dict[str, Any]]:
    """781's kept items (before the freeze), complete ones only, marked unscored."""
    items: list[dict[str, Any]] = []
    try:
        days = sorted(p for p in root.iterdir() if p.is_dir() and _DAY.match(p.name))
    except OSError:
        return []
    for day in days:
        try:
            lines = (day / SIDECAR).read_text("utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                meta = json.loads(line)
            except ValueError:
                continue
            if not isinstance(meta, dict):
                continue
            cid, kind, files = meta.get("id"), meta.get("kind"), meta.get("files")
            if not (isinstance(cid, str) and kind in (KIND_CLIP, KIND_GIST)
                    and isinstance(files, list) and files
                    and all(isinstance(f, str) and _FILE.match(f) for f in files)):
                continue
            if not all((day / f).is_file() for f in files):
                continue
            reading = meta.get("reading") if isinstance(meta.get("reading"), dict) else {}
            items.append({"clip": cid, "kind": kind, "day": day.name, "files": list(files),
                          "paths": [str(day / f) for f in files], "strata": {"kind": kind},
                          "candidate": _candidate(kind, reading, meta.get("names")),
                          "scored": False, "ts": meta.get("ts")})
    return items


def read_frames(item: Mapping[str, Any]) -> list[bytes]:
    """The item's frames, in memory only."""
    return [pathlib.Path(p).read_bytes() for p in item["paths"]]


# ---------------------------------------------------------------- the arms

def _people(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return "0" if value <= 0 else "1" if value == 1 else "2+"
    return str(value)[:TEXT_MAX]


def _text(value: Any) -> str | None:
    return None if value is None else str(value)[:TEXT_MAX]


def _tokens(value: Any) -> dict[str, int | None] | None:
    if not isinstance(value, Mapping):
        return None
    out = {}
    for k in ("in", "out"):
        v = value.get(k)
        out[k] = v if isinstance(v, int) and not isinstance(v, bool) else None
    return out


def empty_row(arm: str, item: Mapping[str, Any]) -> dict[str, Any]:
    return {"arm": arm, "clip": item["clip"], "kind": item.get("kind"),
            "scored": bool(item.get("scored")), "people": None, "doing": None,
            "interruptible": None, "description": None, "wall_s": None, "tokens": None,
            "error": None, "at": utc()}


def answer_row(arm: str, item: Mapping[str, Any], answer: Mapping[str, Any],
               wall_s: float) -> dict[str, Any]:
    """The arm's answer put on the page's fields; anything else it returned dropped."""
    row = empty_row(arm, item)
    row.update({"people": _people(answer.get("people")), "doing": _text(answer.get("doing")),
                "interruptible": _text(answer.get("interruptible")),
                "description": (_text(answer.get("description"))
                                if item.get("kind") == KIND_CLIP else None),
                "wall_s": round(wall_s, 4), "tokens": _tokens(answer.get("tokens"))})
    return row


class RecordedArm:
    """The answer the item's own reader gave at the time (780's first
    candidate): a clip's description, a gist's count, activity and (when it is
    one of the page's three) interruptible. Sends nothing anywhere."""

    name = "recorded"
    live = False

    def answer(self, item: Mapping[str, Any], frames: list[bytes], guard: Any) -> dict[str, Any]:
        c = item.get("candidate") or {}
        if item.get("kind") == KIND_CLIP:
            return {"description": c.get("description")}
        inter = c.get("interruptible")
        return {"people": c.get("count"), "doing": c.get("activity"),
                "interruptible": inter if inter in INTERRUPTIBLE_ANSWERS else None}


ARMS: dict[str, Callable[[], Any]] = {"recorded": RecordedArm}


# ---------------------------------------------------------------- the guard

class LocalSource(benchguard.SshSource):
    """The guard's watch on this box (gx10-1): its own script, run locally."""

    def __init__(self) -> None:  # noqa: D107 -- same shape as SshSource, no ssh
        self.proc = subprocess.Popen(
            ["timeout", str(benchguard.WATCH_MAX_S), sys.executable or "python3", "-u", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.proc.stdin.write(benchguard.REMOTE)
        self.proc.stdin.close()


def default_guard_start(watch: str = "local") -> Callable[[], Any]:
    def start() -> Any:
        return benchguard.start(source=LocalSource() if watch == "local" else None)
    return start


def _guard_when_quiet(guard_start: Callable[[], Any], sleep: Callable[[float], Any],
                      max_s: float) -> Any:
    """The start check until it passes: a REFUSED waits `RESUME_POLL_S` and
    tries again, up to `max_s`; then the refusal stands."""
    waited = 0.0
    while True:
        try:
            return guard_start()
        except benchguard.Stopped:
            raise
        except SystemExit as e:
            if not str(e.code).startswith("REFUSED") or waited >= max_s:
                raise
            print(f"bakeoff: {e.code}; trying again in {RESUME_POLL_S:.0f} s", flush=True)
        sleep(RESUME_POLL_S)
        waited += RESUME_POLL_S


# ------------------------------------------------------------------ the run

def raw_path(out: pathlib.Path, arm: str, items: Iterable[Mapping[str, Any]]) -> pathlib.Path:
    unscored = any(not i.get("scored") for i in items)
    return out / (f"{arm}.unscored.jsonl" if unscored else f"{arm}.jsonl")


def _written(path: pathlib.Path) -> set[str]:
    try:
        lines = path.read_text("utf-8").splitlines()
    except OSError:
        return set()
    done = set()
    for line in lines:
        try:
            done.add(json.loads(line)["clip"])
        except (ValueError, KeyError, TypeError):
            continue
    return done


def run_arm(arm: Any, items: list[dict[str, Any]], out: pathlib.Path, *,
            guard_start: Callable[[], Any] | None = None,
            sleep: Callable[[float], Any] = time.sleep,
            resume_max_s: float = RESUME_MAX_S,
            clock: Callable[[], float] = time.monotonic) -> pathlib.Path:
    """One arm over every item not yet written; returns the raw file's path."""
    path = raw_path(out, arm.name, items)
    done = _written(path)
    todo = [i for i in items if i["clip"] not in done]
    live = bool(getattr(arm, "live", False))
    starter = guard_start or default_guard_start()
    guard = _guard_when_quiet(starter, sleep, resume_max_s) if live and todo else None
    try:
        for item in todo:
            try:
                frames = read_frames(item)
            except OSError as e:
                row = {**empty_row(arm.name, item), "error": f"{type(e).__name__}: {e}"[:ERROR_MAX]}
                _append(path, row)
                continue
            while True:
                t0 = clock()
                try:
                    answer = arm.answer(item, frames, guard)
                    wall = clock() - t0
                    if guard is not None:
                        guard.check()
                    row = answer_row(arm.name, item, answer if isinstance(answer, Mapping)
                                     else {}, wall)
                except benchguard.Stopped as e:
                    print(f"bakeoff: {arm.name} at {item['clip']}: {e.code}; resuming when "
                          f"he is quiet", flush=True)
                    guard.close()
                    guard = None
                    guard = _guard_when_quiet(starter, sleep, resume_max_s)
                    continue
                except Exception as e:  # noqa: BLE001 -- an arm's failure is its row
                    row = {**empty_row(arm.name, item), "wall_s": round(clock() - t0, 4),
                           "error": f"{type(e).__name__}: {e}"[:ERROR_MAX]}
                break
            _append(path, row)
    finally:
        if guard is not None:
            guard.close()
    return path


def _append(path: pathlib.Path, row: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: row[k] for k in sorted(ROW_FIELDS)}, sort_keys=True) + "\n")


# ---------------------------------------------------------------- the score

def _cell() -> dict[str, int]:
    return {"right": 0, "n": 0}


def score(rows: Iterable[Mapping[str, Any]], sample: Mapping[str, Any] | None,
          labels: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """One arm's closed answers against his labels, overall and per stratum."""
    clips = (sample or {}).get("clips") or {}
    ids = list((sample or {}).get("clip_ids") or ())
    by_clip = {r["clip"]: r for r in rows if r.get("scored") and r.get("clip") in clips}
    arms = sorted({str(r.get("arm")) for r in rows})
    labelled = [c for c in ids if c in labels and not labels[c].get("skip")]
    table: dict[str, Any] = {
        "arm": arms[0] if len(arms) == 1 else arms,
        "labelled": len(labelled),
        "skipped": sum(1 for c in ids if c in labels and labels[c].get("skip")),
        "missing": sum(1 for c in labelled if c not in by_clip),
        "errors": sum(1 for c in labelled if c in by_clip and by_clip[c].get("error")),
        "questions": {q: {"all": _cell(), "strata": {}} for q in CLOSED},
        "closed": _cell(),
    }
    for c in labelled:
        row = by_clip.get(c)
        if row is None:
            continue
        strata = clips[c].get("strata") or {}
        for q in CLOSED:
            right = row.get(q) is not None and row.get(q) == labels[c].get(q)
            cells = [table["questions"][q]["all"], table["closed"]]
            for dim, value in strata.items():
                cells.append(table["questions"][q]["strata"].setdefault(dim, {}).setdefault(
                    str(value), _cell()))
            for cell in cells:
                cell["n"] += 1
                cell["right"] += int(right)
    return table


def fmt(cell: Mapping[str, int]) -> str:
    """`right/n`, and a percentage only beside its n."""
    if not cell["n"]:
        return f"{cell['right']}/0"
    return f"{cell['right']}/{cell['n']} ({100.0 * cell['right'] / cell['n']:.0f}%)"


def render(table: Mapping[str, Any]) -> str:
    lines = [f"## arm {table['arm']}",
             f"labelled {table['labelled']}, skipped {table['skipped']}, "
             f"missing rows {table['missing']}, errored rows {table['errors']}; "
             f"closed answers right {fmt(table['closed'])}", "",
             "| question | stratum | value | right/n |", "|---|---|---|---|"]
    for q in CLOSED:
        qs = table["questions"][q]
        lines.append(f"| {q} | all | - | {fmt(qs['all'])} |")
        for dim in sorted(qs["strata"]):
            for value in sorted(qs["strata"][dim]):
                lines.append(f"| {q} | {dim} | {value} | {fmt(qs['strata'][dim][value])} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- the pairs

def _rate(table: Mapping[str, Any]) -> tuple[float, int]:
    c = table["closed"]
    return (c["right"] / c["n"] if c["n"] else 0.0, c["n"])


def blind_pairs(by_arm: Mapping[str, list[Mapping[str, Any]]], sample: Mapping[str, Any],
                labels: Mapping[str, Mapping[str, Any]], *, current: str,
                rng: random.Random | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """`(pairs, key)`: the best two arms by the closed questions, each paired
    with the current path on every scene item both described. The pairs carry
    no arm name; the key alone maps each side to its arm."""
    if current not in by_arm:
        raise SystemExit(f"REFUSED: no rows for the current path {current!r}")
    rng = rng or random.SystemRandom()
    ranked = sorted((a for a in by_arm if a != current),
                    key=lambda a: (-_rate(score(by_arm[a], sample, labels))[0],
                                   -_rate(score(by_arm[a], sample, labels))[1], a))
    best = ranked[:2]
    clips = sample.get("clips") or {}

    def descs(arm: str) -> dict[str, str]:
        return {r["clip"]: r["description"] for r in by_arm[arm]
                if r.get("scored") and not r.get("error")
                and (clips.get(r["clip"]) or {}).get("kind") == KIND_CLIP
                and isinstance(r.get("description"), str) and r["description"].strip()}

    base = descs(current)
    raw: list[tuple[str, str, str, str]] = []
    for arm in best:
        mine = descs(arm)
        for cid in sample.get("clip_ids") or ():
            if cid in base and cid in mine:
                raw.append((cid, arm, mine[cid], base[cid]))
    rng.shuffle(raw)
    pairs: list[dict[str, Any]] = []
    key: dict[str, Any] = {"current": current, "arms": best, "pairs": {}}
    for n, (cid, arm, theirs, ours) in enumerate(raw, 1):
        pid = f"p{n:03d}"
        sides = [(current, ours), (arm, theirs)]
        rng.shuffle(sides)
        pairs.append({"pair": pid, "clip": cid, "a": sides[0][1], "b": sides[1][1]})
        key["pairs"][pid] = {"a": sides[0][0], "b": sides[1][0]}
    return pairs, key


# ---------------------------------------------------------------- the files

def read_raw(raw: pathlib.Path) -> dict[str, list[dict[str, Any]]]:
    """Every scored arm's rows (`<arm>.jsonl`; unscored files and the pair files skipped)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(raw.glob("*.jsonl")):
        if path.name.endswith(".unscored.jsonl") or path.name == PAIRS_FILE:
            continue
        rows = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line]
        out[path.name[:-len(".jsonl")]] = rows
    return out


def _write_json(path: pathlib.Path, body: Any) -> None:
    path.write_text(json.dumps(body, indent=1, sort_keys=True) + "\n", "utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "score", "pairs"):
        p = sub.add_parser(name)
        p.add_argument("--raw", type=pathlib.Path, default=DEFAULT_RAW)
        p.add_argument("--store", default=STORE_URI)
        if name == "run":
            p.add_argument("--arm", required=True, choices=sorted(ARMS))
            p.add_argument("--yardstick", type=pathlib.Path,
                           default=pathlib.Path(YARDSTICK_DEFAULT_DIR).expanduser())
            p.add_argument("--unscored", nargs="?", type=pathlib.Path, default=None,
                           const=pathlib.Path(SCENES_DEFAULT_DIR).expanduser(),
                           help="before the freeze: 781's kept items, marked unscored")
            p.add_argument("--watch", choices=("local", "ssh"), default="local")
            p.add_argument("--resume-max-s", type=float, default=RESUME_MAX_S)
        if name == "pairs":
            p.add_argument("--current", required=True)
    args = ap.parse_args(argv)

    if args.cmd == "run":
        if args.unscored is not None:
            items = load_unscored(args.unscored)
        else:
            conn = open_store(args.store)
            try:
                items = load_items(conn, linked=args.yardstick)
            finally:
                conn.close()
        if not items:
            raise SystemExit("REFUSED: no item to run")
        arm = ARMS[args.arm]()
        path = run_arm(arm, items, args.raw, guard_start=default_guard_start(args.watch),
                       resume_max_s=args.resume_max_s)
        print(f"bakeoff: {arm.name}: {len(items)} items -> {os.path.relpath(path)}")
        return 0

    conn = open_store(args.store)
    try:
        sample, latest = read_sample(conn), read_labels(conn)
    finally:
        conn.close()
    if sample is None:
        raise SystemExit("REFUSED: the yardstick sample is not frozen yet; nothing is scored")
    by_arm = read_raw(args.raw)
    if args.cmd == "score":
        tables = {arm: score(rows, sample, latest) for arm, rows in by_arm.items()}
        _write_json(args.raw / SCORE_FILE, tables)
        for name in sorted(tables):
            print(render(tables[name]))
        return 0
    pairs, key = blind_pairs(by_arm, sample, latest, current=args.current)
    with open(args.raw / PAIRS_FILE, "w", encoding="utf-8") as fh:
        for p in pairs:
            fh.write(json.dumps(p, sort_keys=True) + "\n")
    _write_json(args.raw / PAIRS_KEY_FILE, key)
    print(f"bakeoff: {len(pairs)} blind pairs ({', '.join(key['arms'])} against "
          f"{args.current}); the key is {PAIRS_KEY_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
