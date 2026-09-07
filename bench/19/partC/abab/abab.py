#!/usr/bin/env python3
"""The four arms of task 19 Part C side by side: A1 B1 A2 B2, the drift, the medians.

Part C: "The ten harness turns of `bench/15/partD/run_turns.sh`, unchanged, on
each arm, twice each in ABAB order so that drift is visible. The table is task
15 D.3's ... Add per arm: Tier A's decode rate from the ledger, GPU power at
1 Hz on this box, and the STT path's own first-partial and final latency."

This computes NOTHING from raw data. Every number here is read out of an
artefact one of task 15's own post-processing scripts wrote for one arm, and
the arithmetic on top of them is percentiles and subtraction:

  * `arm-summary.md` (`bench/12/partE/arm_summary.py`) -- the per-turn table:
    eos>final, TTFT, eos>audio, first clause>first audio, total, underruns,
    `behind` %, prompt and cached tokens; and its hold table's `hold s`.
  * `arm-extras.md` (`bench/14/partD/arm_extras.py`) -- the aggregates that are
    not per turn, above all **underruns per 100 chunks**.
  * `extras.json` (`bench/19/partC/abab/extras.py`) -- the three columns task
    19 adds: Tier A's decode rate off the ledger, GPU power at 1 Hz, and the
    STT path's first-partial and final latency.

WHY IT PARSES MARKDOWN. `bench/15/partD/compare.py` is task 15's own
comparison and it does exactly this -- it re-reads `measure.md`'s tables with a
regex rather than recomputing them -- so the shape is the one this repo already
uses for cross-arm tables. (`compare.py` itself cannot be imported: it prints
its table at module level against three hard-coded paths.) The parse is by
COLUMN NAME, not position, so a script that grows a column does not silently
shift these numbers.

THE THREE TABLES

  1. **The four arms**, one column each in run order A1 B1 A2 B2, every span at
     p50 over the arm's ten turns (nearest rank, `bench/15/partD/compare.py`'s
     convention), and the aggregates as aggregates.
  2. **Drift**, A1 vs A2 and B1 vs B2: the same arm, an hour apart, with a
     switch and a cold start in between. A difference here is the size of the
     error bar on the A-vs-B comparison, which is the entire reason the brief
     asks for ABAB rather than AB.
  3. **The arm medians**: the ten turns of A1 and the ten of A2 POOLED and the
     p50 taken over the twenty, likewise B. Pooling rather than averaging two
     p50s keeps it a median of turns, and the count is printed beside it.

USAGE

    uv run python bench/19/partC/abab/abab.py
    uv run python bench/19/partC/abab/abab.py --out bench/19/partC/abab/abab.md
    uv run python bench/19/partC/abab/abab.py --dry-run     # the files it reads

Reads only files under `runs/`. No network, no store, nothing started.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import pathlib
import re
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent

#: The four slots, in the order they are run. `run_arm.sh` names the
#: directories `<slot>-<arm>`.
SLOTS = ("A1-local", "B1-remote", "A2-local", "B2-remote")
DRIFT_PAIRS = (("A1-local", "A2-local"), ("B1-remote", "B2-remote"))
ARMS = {"local": ("A1-local", "A2-local"), "remote": ("B1-remote", "B2-remote")}


# ------------------------------------------------------------------ helpers


def pct(values: list[float], p: float) -> float | None:
    """Nearest rank: `bench/15/partD/compare.py`'s k = ceil(p/100 * n)."""
    ordered = sorted(v for v in values if v is not None)
    if not ordered:
        return None
    k = max(1, math.ceil(p / 100.0 * len(ordered)))
    return ordered[min(k, len(ordered)) - 1]


def num(text: str | None) -> float | None:
    """One markdown cell to a number. `-`, `**n**`, backticks and blanks are None."""
    if text is None:
        return None
    cleaned = text.strip().strip("*").strip("`").replace(",", "").strip()
    if cleaned in ("", "-", "—", "n/a", "NA", "None"):
        return None
    with contextlib.suppress(ValueError):
        return float(cleaned)
    return None


def f(value: float | None, digits: int = 3) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def md_table(text: str, *columns: str) -> list[dict[str, str]]:
    """The rows of the first markdown table whose header carries all `columns`.

    Returned as dicts keyed by the header's own column names, so a column that
    moves does not move these numbers with it, and a file with three tables
    that all start `| # | run |` (which `arm-summary.md` is) is disambiguated by
    naming a column only the wanted one has.
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        head = cells(line)
        if not head or not set(columns) <= set(head):
            continue
        if i + 1 >= len(lines) or not set(lines[i + 1].replace("|", "").strip()) <= set("- :"):
            continue
        rows = []
        for row_line in lines[i + 2:]:
            if not row_line.startswith("|"):
                break
            values = cells(row_line)
            rows.append({key: values[j] if j < len(values) else "" for j, key in enumerate(head)})
        return rows
    return []


def kv_table(text: str) -> dict[str, str]:
    """`arm_extras.py`'s `| number | value | source |` rows, by their label."""
    out: dict[str, str] = {}
    for row in md_table(text, "number", "value"):
        label = row.get("number", "").strip().strip("*")
        if label:
            out[label] = row.get("value", "").strip()
    return out


# --------------------------------------------------------------- one arm


#: `(key, the arm-summary.md column it comes from, digits)`.
TURN_SPANS = (
    ("eos_to_final", "eos>final", 3),
    ("ttft", "TTFT", 3),
    ("eos_to_audio", "eos>audio", 3),
    ("first_clause_to_audio", "first clause>first audio", 3),
    ("total", "total (eos>audio.end)", 2),
    ("underruns", "underruns", 0),
    ("behind_pct", "behind %", 1),
    ("prompt_tokens", "prompt tok", 0),
    ("cached_tokens", "cached tok", 0),
)

#: How every row of the three tables is labelled and rounded.
ROW_LABELS = (
    ("eos_to_final", "eos -> final s", 3),
    ("ttft", "TTFT (send -> first delta) s", 3),
    ("eos_to_audio", "eos -> first audio s", 3),
    ("first_clause_to_audio", "first clause -> first audio s", 3),
    ("total", "total (eos -> audio.end) s", 2),
    ("behind_pct", "`behind` as % of the reply's wall", 1),
    ("prompt_tokens", "prompt tokens", 0),
    ("cached_tokens", "cached tokens", 0),
    ("hold_s", "hold s", 3),
    ("decode_tok_s", "**Tier A decode tok/s** (ledger)", 2),
    ("stt_first_partial_s", "**STT first partial s** (harness)", 3),
    ("stt_final_s", "**STT final s** (harness, eos -> final)", 3),
    ("stt_commit_to_final_ms", "STT commit -> final ms (gateway)", 1),
)


class Arm:
    """One slot's artefacts, parsed. Missing files are recorded, never faked."""

    def __init__(self, path: pathlib.Path) -> None:
        self.path = path
        self.slot = path.name
        self.missing: list[str] = []
        self.turns: dict[str, dict[str, float | None]] = {}
        self.aggregate: dict[str, float | None] = {}
        self.notes: list[str] = []
        self._load()

    # -- loading ---------------------------------------------------------
    def _read(self, name: str) -> str | None:
        path = self.path / name
        if not path.exists():
            self.missing.append(name)
            return None
        return path.read_text(encoding="utf-8")

    def _load(self) -> None:
        summary = self._read("arm-summary.md")
        if summary:
            # arm-summary.md holds three tables that all begin `| # | run |`;
            # each is picked by a column only it has.
            for row in md_table(summary, "#", "run", "eos>final"):
                run = row.get("run", "").strip().strip("`")
                if not run:
                    continue
                entry = self.turns.setdefault(run, {})
                entry["clean"] = 1.0 if row.get("clean", "").strip() == "y" else 0.0
                for key, column, _digits in TURN_SPANS:
                    if column in row:
                        entry[key] = num(row[column])
            # the hold table, present only when the arm ran `first_clause_hold`
            for row in md_table(summary, "#", "run", "hold s"):
                run = row.get("run", "").strip().strip("`")
                if run in self.turns:
                    self.turns[run]["hold_s"] = num(row["hold s"])

        extras_md = self._read("arm-extras.md")
        if extras_md:
            kv = kv_table(extras_md)
            self.aggregate["underruns_per_100_chunks"] = num(kv.get("underruns per 100 chunks"))
            self.aggregate["underruns_total"] = num(kv.get("underruns, total"))
            self.aggregate["chunks_total"] = num(kv.get("chunks, total"))
            self.aggregate["behind_ms_total"] = num(kv.get("behind_ms, total"))
            self.aggregate["turns_joined"] = num(kv.get("turns joined to Pi playback"))

        extras_json = self.path / "extras.json"
        self.extras: dict = {}
        if extras_json.exists():
            self.extras = json.loads(extras_json.read_text(encoding="utf-8"))
            for turn in self.extras.get("turns", []):
                run = turn.get("run")
                if not run:
                    continue
                entry = self.turns.setdefault(run, {})
                entry["decode_tok_s"] = (turn.get("decode") or {}).get("tok_s")
                entry["stt_first_partial_s"] = (turn.get("feed_stt") or {}).get("first_partial_s")
                entry["stt_final_s"] = (turn.get("feed_stt") or {}).get("final_s")
                entry["stt_commit_to_final_ms"] = (
                    (turn.get("marks_stt") or {}).get("commit_to_final_ms"))
            gpu = self.extras.get("gpu") or {}
            self.aggregate["gpu_power_p50"] = gpu.get("power_p50")
            self.aggregate["gpu_power_p90"] = gpu.get("power_p90")
            self.aggregate["gpu_power_max"] = gpu.get("power_max")
            self.aggregate["gpu_samples"] = gpu.get("n")
            tiers = self.extras.get("tiers") or {}
            self.aggregate["tier_a_running_max"] = tiers.get("a_running_max")
            self.aggregate["tier_b_running_max"] = tiers.get("b_running_max")
            self.aggregate["tier_b_poll_p50"] = tiers.get("b_ms_p50")
        else:
            self.missing.append("extras.json")

        preflight = self.path / "00-preflight.txt"
        if preflight.exists():
            text = preflight.read_text(encoding="utf-8", errors="replace")
            for key in ("BRAIN_VOICE_STT_URL", "BRAIN_VOICE_TTS_URL", "BRAIN_TIER_B_URL"):
                match = re.search(rf"{key}\s+(\S+)", text)
                if match:
                    self.notes.append(f"{key}={match.group(1)}")
            head = re.search(r"^([0-9a-f]{40})$", text, re.MULTILINE)
            if head:
                self.head = head.group(1)[:12]
                self.notes.insert(0, f"HEAD {self.head}")

    # -- reading ---------------------------------------------------------
    @property
    def present(self) -> bool:
        return bool(self.turns)

    def values(self, key: str) -> list[float]:
        return [v[key] for v in self.turns.values()
                if isinstance(v.get(key), int | float)]

    def p50(self, key: str) -> float | None:
        return pct(self.values(key), 50)

    def p90(self, key: str) -> float | None:
        return pct(self.values(key), 90)


# ------------------------------------------------------------------ render


def four_arms(arms: dict[str, Arm]) -> list[str]:
    names = [slot for slot in SLOTS if slot in arms]
    out = ["| span (p50 over the arm's turns) | " + " | ".join(f"`{n}`" for n in names) + " |",
           "|" + "---|" * (len(names) + 1)]
    for key, label, digits in ROW_LABELS:
        row = [f(arms[n].p50(key), digits) for n in names]
        out.append(f"| {label} | " + " | ".join(row) + " |")
    aggregates = (
        ("underruns_per_100_chunks", "**underruns per 100 chunks** (whole arm)", 2),
        ("underruns_total", "underruns, total", 0),
        ("chunks_total", "chunks, total", 0),
        ("turns_joined", "turns joined to Pi playback", 0),
        ("gpu_power_p50", "**GPU power W p50** (1 Hz, whole arm)", 2),
        ("gpu_power_p90", "GPU power W p90", 2),
        ("gpu_power_max", "GPU power W max", 2),
        ("gpu_samples", "GPU samples", 0),
        ("tier_a_running_max", "Tier A running, max", 1),
        ("tier_b_running_max", "Tier B running, max (arm's address)", 1),
        ("tier_b_poll_p50", "Tier B /metrics round trip s, p50", 4),
    )
    for key, label, digits in aggregates:
        row = [f(arms[n].aggregate.get(key), digits) for n in names]
        out.append(f"| {label} | " + " | ".join(row) + " |")
    return out


def drift(arms: dict[str, Arm]) -> list[str]:
    out = ["| span | pair | first | second | second - first | % of first |",
           "|---|---|---|---|---|---|"]
    for first, second in DRIFT_PAIRS:
        if first not in arms or second not in arms:
            out.append(f"| — | `{first}` vs `{second}` | one of the two has not been run | | | |")
            continue
        for key, label, digits in ROW_LABELS:
            a, b = arms[first].p50(key), arms[second].p50(key)
            delta = None if a is None or b is None else b - a
            share = None if not a or delta is None else 100.0 * delta / abs(a)
            out.append(f"| {label} | `{first}` vs `{second}` | {f(a, digits)} | {f(b, digits)} | "
                       f"{f(delta, digits)} | {f(share, 1)} |")
        for key, label, digits in (("underruns_per_100_chunks", "underruns per 100 chunks", 2),
                                   ("gpu_power_p50", "GPU power W p50", 2)):
            a = arms[first].aggregate.get(key)
            b = arms[second].aggregate.get(key)
            delta = None if a is None or b is None else b - a
            share = None if not a or delta is None else 100.0 * delta / abs(a)
            out.append(f"| {label} | `{first}` vs `{second}` | {f(a, digits)} | {f(b, digits)} | "
                       f"{f(delta, digits)} | {f(share, 1)} |")
    return out


def medians(arms: dict[str, Arm]) -> list[str]:
    """The two arms' pooled turns: the p50 over twenty, not the mean of two p50s."""
    def pooled(arm_name: str, key: str) -> list[float]:
        out: list[float] = []
        for slot in ARMS[arm_name]:
            if slot in arms:
                out.extend(arms[slot].values(key))
        return out

    out = ["| span | local (A1+A2) | n | remote (B1+B2) | n | remote - local | % of local |",
           "|---|---|---|---|---|---|---|"]
    for key, label, digits in ROW_LABELS:
        local, remote = pooled("local", key), pooled("remote", key)
        a, b = pct(local, 50), pct(remote, 50)
        delta = None if a is None or b is None else b - a
        share = None if not a or delta is None else 100.0 * delta / abs(a)
        out.append(f"| {label} | {f(a, digits)} | {len(local)} | {f(b, digits)} | {len(remote)} | "
                   f"{f(delta, digits)} | {f(share, 1)} |")

    # The underrun rate is a ratio of two sums, so it is pooled as sums.
    def rate(arm_name: str) -> tuple[float | None, int]:
        under = chunks = 0.0
        seen = 0
        for slot in ARMS[arm_name]:
            arm = arms.get(slot)
            if not arm:
                continue
            u, c = arm.aggregate.get("underruns_total"), arm.aggregate.get("chunks_total")
            if u is None or c is None:
                continue
            under += u
            chunks += c
            seen += 1
        return (100.0 * under / chunks if chunks else None), seen

    (local_rate, ln), (remote_rate, rn) = rate("local"), rate("remote")
    delta = None if local_rate is None or remote_rate is None else remote_rate - local_rate
    share = None if not local_rate or delta is None else 100.0 * delta / abs(local_rate)
    plural = lambda n: "arm" if n == 1 else "arms"  # noqa: E731
    out.append(f"| **underruns per 100 chunks** (summed) | {f(local_rate, 2)} | "
               f"{ln} {plural(ln)} | {f(remote_rate, 2)} | {rn} {plural(rn)} | "
               f"{f(delta, 2)} | {f(share, 1)} |")

    def mean(arm_name: str, key: str) -> float | None:
        vals = [arms[s].aggregate.get(key) for s in ARMS[arm_name] if s in arms]
        vals = [v for v in vals if isinstance(v, int | float)]
        return statistics.fmean(vals) if vals else None

    for key, label, digits in (("gpu_power_p50", "GPU power W p50 (mean of the two arms)", 2),
                               ("tier_b_poll_p50", "Tier B /metrics round trip s p50", 4)):
        a, b = mean("local", key), mean("remote", key)
        delta = None if a is None or b is None else b - a
        share = None if not a or delta is None else 100.0 * delta / abs(a)
        out.append(f"| {label} | {f(a, digits)} | — | {f(b, digits)} | — | {f(delta, digits)} | "
                   f"{f(share, 1)} |")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs-dir", default=str(HERE / "runs"))
    ap.add_argument("--out", default=None, help="write the tables here as well as to stdout")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the files each arm would be read from, and stop")
    args = ap.parse_args()

    runs_dir = pathlib.Path(args.runs_dir).expanduser()

    if args.dry_run:
        print(f"# abab.py --dry-run: it reads files and nothing else, under {runs_dir}")
        for slot in SLOTS:
            path = runs_dir / slot
            print(f"\n== {slot}   {'(present)' if path.exists() else '(NOT RUN YET)'}")
            for name in ("arm-summary.md", "arm-extras.md", "extras.json", "00-preflight.txt"):
                mark = "ok     " if (path / name).exists() else "missing"
                print(f"  {mark} {path / name}")
        print("\n# then: the four-arm table, the A1-vs-A2 / B1-vs-B2 drift, and the arm medians")
        print(f"# would write: {args.out}" if args.out else "# would write: stdout only")
        return 0

    arms: dict[str, Arm] = {}
    for slot in SLOTS:
        path = runs_dir / slot
        if path.is_dir():
            arms[slot] = Arm(path)

    lines: list[str] = []
    lines.append("# Task 19 Part C: the ten turns on each arm, twice each, ABAB")
    lines.append("")
    lines.append("Every number is read out of the arm's own artefacts: `arm-summary.md` "
                 "(`bench/12/partE/arm_summary.py`), `arm-extras.md` "
                 "(`bench/14/partD/arm_extras.py`) and `extras.json` "
                 "(`bench/19/partC/abab/extras.py`). p50 is nearest rank over the arm's own "
                 "turns; the ten turns of each arm are the same ten inputs "
                 "(`bench/10/inputs.tsv`), fed by `bench/15/partD/run_turns.sh` unchanged.")
    lines.append("")
    for slot in SLOTS:
        arm = arms.get(slot)
        if arm is None:
            lines.append(f"* `{slot}`: **not run**")
            continue
        note = f" — {'; '.join(arm.notes)}" if arm.notes else ""
        miss = f" — missing: {', '.join(arm.missing)}" if arm.missing else ""
        lines.append(f"* `{slot}`: {len(arm.turns)} turn row(s){note}{miss}")
    lines.append("")

    lines.append("## 1. The four arms, in run order")
    lines.append("")
    if arms:
        lines.extend(four_arms(arms))
    else:
        lines.append("_No arm has been run yet._")
    lines.append("")

    lines.append("## 2. Drift: the same arm, an hour and one switch apart")
    lines.append("")
    lines.append("A1 vs A2 and B1 vs B2 are the same arm on the same ten inputs with a switch, a "
                 "cold start and about an hour in between. Whatever moves here is the error bar on "
                 "the local-vs-remote comparison in table 3.")
    lines.append("")
    lines.extend(drift(arms))
    lines.append("")

    lines.append("## 3. The arm medians: the two runs of each arm pooled")
    lines.append("")
    lines.extend(medians(arms))
    lines.append("")
    lines.append("`remote - local` is positive when the remote arm is slower or larger. The "
                 "underrun rate is pooled as sums (total underruns over total chunks), not as a "
                 "median of two rates.")

    text = "\n".join(lines) + "\n"
    sys.stdout.write(text)
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8")
        print(f"\n<!-- written to {args.out} -->")
    return 0


if __name__ == "__main__":
    sys.exit(main())
