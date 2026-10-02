"""Tasks 132 + 133: one pass over gx10-1's 40 labelled frames, two arms.

WHY ONE PASS: both briefs' open questions are measurements on Tier B over the
SAME frames, and planning ruled one run answers both. The frames are gx10-1's
and the LABELS are gx10-1's -- read from its manifest, never inferred from the
image and never from my reading of the filenames.

ARM G (brief 132): the gist's two-line prompt. Is `interruptible` still 0.0 or
1.0 with nothing between when a person is in frame (40 of 40 were on an empty
room), and does the enum DISCRIMINATE -- reported by frame label, with the
empty-room half as the control that makes `idle` readable rather than a verdict
about the prompt.

ARM C (brief 133): the camera tool's body, asking the closed `people_in_frame`
question. The parser is gx10-1's and not built yet, so this is the PRE-BUILD
read: the parse rate of the raw answers and the disagreements with the label,
listed by frame.

BOTH ARMS SEND PRODUCTION'S BODY KEY FOR KEY, including
`chat_template_kwargs.enable_thinking: False`. Task 132's n=1 dry run omitted it
against a thinking engine and both arms burned 200 tokens into an EMPTY content
field: a bench that does not send production's body is benching a different
robot. The two bodies differ and are built from the two production call sites --
the gist's `TierBClient.complete` (priority 1, 640 px q85, GIST_MAX_TOKENS) and
the camera tool's `camera()` (priority 0, DESCRIBE_SYSTEM, question first,
max_tokens 600, 640 px at the tool's own quality).

WHAT IS RECORDED: per call the completion tokens, `finish_reason`, latency, the
engine's own `_count` deltas (a row is KEPT only where each is exactly 1), the
PARSE, and LENGTHS. **No sentence and no description is written anywhere.** The
frames are images of Ryan's home: they live on /dev/shm for the run, never under
the repo, and the caller removes them and records the removal.

    python bench/133/gx10-2/bench_frames.py --frames /dev/shm/hexapod-133 \
        --manifest /dev/shm/hexapod-133/frames-manifest.txt --out bench/133/gx10-2
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import pathlib
import re
import statistics
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "perception" / "src"))
sys.path.insert(0, str(REPO / "brain" / "src"))

import brain.tools.camera as camera_tool  # noqa: E402
import brain.tools.config as tools_config  # noqa: E402
import perception.gist as gist_mod  # noqa: E402

DEFAULT_QUESTION = camera_tool.DEFAULT_QUESTION
DESCRIBE_SYSTEM = camera_tool.DESCRIBE_SYSTEM
camera_downscale = camera_tool.downscale
DEFAULT_CAMERA_JPEG_QUALITY = tools_config.DEFAULT_CAMERA_JPEG_QUALITY
DEFAULT_CAMERA_MAX_PX = tools_config.DEFAULT_CAMERA_MAX_PX
DEFAULT_CAMERA_MAX_TOKENS = tools_config.DEFAULT_CAMERA_MAX_TOKENS
ACTIVITIES = gist_mod.ACTIVITIES
GIST_MAX_TOKENS = gist_mod.GIST_MAX_TOKENS
GIST_SYSTEM = gist_mod.GIST_SYSTEM
GIST_PRIORITY = gist_mod.PRIORITY
GIST_QUESTION = gist_mod.QUESTION
downscale_jpeg = gist_mod.downscale_jpeg
parse_structured = gist_mod.parse_structured

#: The held two-line prompt, from `bench/132/gist-system-two-lines.patch`. Held
#: here as well because the module's copy is the LIVE prompt and a bench must
#: never be the thing that publishes one.
TWO_LINE_SUFFIX = (
    " Then, on two further lines and nothing else, answer:\n"
    "activity: one of idle, desk, eating, talking, moving, resting, unknown\n"
    "interruptible: a number from 0 to 1, how free the person looks to be "
    "interrupted right now (1 is free, 0 is deeply occupied)"
)
GIST_SYSTEM_TWO_LINE = GIST_SYSTEM + TWO_LINE_SUFFIX

#: BRIEF 133's closed second question, asked through the camera tool's own
#: prompt and question slot. The parser is gx10-1's; this run reads how often
#: the ANSWER is parseable at all, which is the number that decides whether the
#: parser is worth building in that shape.
COUNT_QUESTION = (
    f"{DEFAULT_QUESTION} Then, on a final line and nothing else, answer:\n"
    "people_in_frame: <integer>"
)
_COUNT_LINE = re.compile(r"^\s*[-*]?\s*people_in_frame\s*[:=]\s*(\d{1,3})\b",
                         re.IGNORECASE | re.MULTILINE)

ENV_FILES = ("/home/ryan/.config/hexapod/speech-box.env",)
KEY_NAMES = ("PERCEPTION_GIST_KEY", "BRAIN_TIER_B_KEY", "VLLM_API_KEY")
URL = "http://192.168.200.2:8004"
MODEL = "tier-b"
#: ONE CEILING PER ARM, AND FOR OPPOSITE REASONS -- the smoke run made this a
#: correction rather than a choice.
#:
#: ARM G runs ABOVE its live ceiling (81) because the question is how long the
#: answer WANTS to be: the increment is what sets the ceiling, so the bench must
#: not impose it. Rows over 81 are counted and reported.
#:
#: ARM C runs AT the camera tool's live ceiling (600), not above it, because the
#: closed `people_in_frame:` line is the LAST thing in the answer and the camera
#: prompt asks for a thorough description first. A cut there removes exactly the
#: field 133 is measuring -- so the only honest reading of "does the line
#: survive" is at the ceiling the robot really uses. The smoke run read 180
#: completion tokens on an EMPTY room, so an occupied frame has room to approach
#: 600, and a bench ceiling of 220 would have manufactured truncations that
#: production would never see and reported them as an unparseable answer.
BENCH_MAX_TOKENS_GIST = 220
BENCH_MAX_TOKENS_CAMERA = DEFAULT_CAMERA_MAX_TOKENS
_SERIES = re.compile(r"^(vllm:(?:request_queue_time_seconds|prefill_time_seconds|"
                     r"request_inference_time_seconds)_count)\{[^}]*\}\s+([0-9.e+]+)$")


def read_key() -> str:
    """By a parser that does not execute. Never printed, never on a command line."""
    for path in ENV_FILES:
        p = pathlib.Path(path)
        if not p.exists():
            continue
        for raw in p.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            if name.strip() in KEY_NAMES:
                return value.strip().strip('"').strip("'")
    raise SystemExit("no Tier B key in the env file(s); nothing was printed")


def metrics(key: str) -> dict[str, float]:
    req = urllib.request.Request(f"{URL}/metrics",
                                 headers={"Authorization": f"Bearer {key}"})
    out: dict[str, float] = {}
    with urllib.request.urlopen(req, timeout=30.0) as reply:
        for line in reply.read().decode().splitlines():
            found = _SERIES.match(line.strip())
            if found:
                out[found.group(1)] = out.get(found.group(1), 0.0) + float(found.group(2))
    return out


def post(payload: dict, key: str, *, timeout: float = 180.0) -> dict:
    req = urllib.request.Request(
        f"{URL}/v1/chat/completions", method="POST",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as reply:
        return json.loads(reply.read())


def gist_body(frame_b64: str) -> dict:
    """`TierBClient.complete`'s body, key for key (gist.py:1046)."""
    return {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": GIST_SYSTEM_TWO_LINE},
            {"role": "user", "content": [
                {"type": "text", "text": GIST_QUESTION},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/jpeg;base64,{frame_b64}"}},
            ]},
        ],
        "priority": GIST_PRIORITY,
        "chat_template_kwargs": {"enable_thinking": False},
        "max_tokens": BENCH_MAX_TOKENS_GIST,
    }


def camera_body(frame_b64: str) -> dict:
    """The camera tool's call, key for key (`camera.py:605-620`): priority 0,
    `thinking=False`, DESCRIBE_SYSTEM, the question BEFORE the image."""
    return {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": DESCRIBE_SYSTEM},
            {"role": "user", "content": [
                {"type": "text", "text": COUNT_QUESTION},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/jpeg;base64,{frame_b64}"}},
            ]},
        ],
        "priority": 0,
        "chat_template_kwargs": {"enable_thinking": False},
        "max_tokens": BENCH_MAX_TOKENS_CAMERA,
    }


def one_call(body: dict, key: str) -> dict:
    t0 = time.perf_counter()
    try:
        reply = post(body, key)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1)}
    latency_ms = (time.perf_counter() - t0) * 1000.0
    choice = (reply.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    raw = message.get("content") or ""
    usage = reply.get("usage") or {}
    return {
        "latency_ms": round(latency_ms, 1),
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "finish_reason": choice.get("finish_reason"),
        "raw_chars": len(raw),
        # The reasoning field's LENGTH, because an empty `content` beside a full
        # token count is what the 132 dry run read and nothing said where they went.
        "reasoning_chars": len(message.get("reasoning_content") or ""),
        "_raw": raw,
    }


def engine_log_since(stamp: str, *, container_hint: str = "tier-b") -> dict:
    """New ERROR-ish lines in the ENGINE'S OWN LOG since `stamp`. Never raises.

    **EARNED FROM gx10-1's 2026-10-02 finding and it is the whole reason this
    exists.** Its replay child lost CUDA resources three times in nine hours
    (`Failed to retain CUDA primary context`, `nvjpeg allocator failure`) and
    **exited 0 with a complete-looking 585 KB report**: a DEGRADED call looks
    exactly like a finished one from the caller's side. The `_count` delta gate
    below catches a call that never reached the engine; it cannot catch one the
    engine answered badly.

    So before this run concludes "the model would not answer the closed
    question", it asks the engine what it was doing. `docker logs` only -- never
    `docker exec` on a live container (CLAUDE.md) -- and the result is a COUNT
    plus at most two short matched lines, because the engine's log is not a
    record this bench owns.
    """
    import subprocess
    try:
        names = subprocess.run(["docker", "ps", "--format", "{{.Names}}"],
                               capture_output=True, text=True, timeout=20)
        container = next((n for n in names.stdout.split()
                          if container_hint in n.lower()), "")
        if not container:
            return {"container": None, "why": "no running container matched"}
        logs = subprocess.run(["docker", "logs", "--since", stamp, container],
                              capture_output=True, text=True, timeout=30)
        text = (logs.stdout or "") + (logs.stderr or "")
        hits = [ln.strip()[:160] for ln in text.splitlines()
                if any(w in ln.lower() for w in
                       ("error", "allocator", "cuda", "out of memory", "nvjpeg",
                        "traceback", "abort"))]
        return {"container": container, "lines_since": len(text.splitlines()),
                "suspicious": len(hits), "sample": hits[:2]}
    except Exception as exc:  # noqa: BLE001 - an instrument never costs the run
        return {"container": None, "why": f"{type(exc).__name__}: {exc}"}


def label_of(name: str) -> str:
    """WITH A PERSON or EMPTY, from gx10-1's naming, CHECKED against its manifest
    by `check_labels` before any arm runs."""
    return "person" if name.startswith("present_") else "empty"


def check_labels(frames: list[pathlib.Path], manifest: pathlib.Path) -> dict:
    """The labels come from the MANIFEST, never from my reading of the names.

    gx10-1's own caution: it inferred the pairing from the filenames and said so,
    and the manifest is the record. This refuses to run if the two disagree,
    because a label that is wrong makes every number below a different claim.
    """
    text = manifest.read_text(errors="replace") if manifest.exists() else ""
    out = {"manifest": str(manifest), "manifest_bytes": len(text),
           "named_person": sum(1 for p in frames if label_of(p.name) == "person"),
           "named_empty": sum(1 for p in frames if label_of(p.name) == "empty"),
           "in_manifest": 0, "missing_from_manifest": [], "disagreements": []}
    for p in frames:
        if p.name in text:
            out["in_manifest"] += 1
        else:
            out["missing_from_manifest"].append(p.name)
    #: A manifest line that names a frame AND a presence word is checked against
    #: the filename's claim. The vocabulary is deliberately wide: the manifest is
    #: gx10-1's format, not mine, so a word it does not use must read as "no
    #: statement" and never as agreement.
    for line in text.splitlines():
        for p in frames:
            if p.name not in line:
                continue
            low = line.lower()
            says_person = any(w in low for w in ("present", "person", "people", "ryan"))
            says_empty = any(w in low for w in ("empty", "absent", "nobody", "no one"))
            if says_person and not says_empty and label_of(p.name) != "person":
                out["disagreements"].append(p.name)
            if says_empty and not says_person and label_of(p.name) != "empty":
                out["disagreements"].append(p.name)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--manifest", default="")
    ap.add_argument("--out", default=str(REPO / "bench" / "133" / "gx10-2"))
    ap.add_argument("--labels-from-names", action="store_true",
                    help="proceed with labels derived from the filenames, "
                         "recording that provenance in the summary")
    ap.add_argument("--dry-run", action="store_true",
                    help="two frames, one of each label, one call per arm")
    args = ap.parse_args()

    root = pathlib.Path(args.frames)
    frames = sorted(p for p in root.glob("*.jpg"))
    if not frames:
        raise SystemExit(f"no *.jpg under {root}")
    manifest = pathlib.Path(args.manifest or (root / "frames-manifest.txt"))
    labels = check_labels(frames, manifest)
    #: THE PROVENANCE OF THE LABELS IS RECORDED, NOT ASSUMED. gx10-1's manifest is
    #: the record and the filenames are its own inference from them ("check that
    #: pairing against the manifest rather than against my reading of the
    #: filenames"), so a run without the manifest is allowed ONLY with
    #: `--labels-from-names` and says so in its summary. Every per-call row is
    #: keyed by frame NAME, so a by-label breakdown is a pure re-read once the
    #: manifest's text arrives -- the 80 engine calls never have to be repeated.
    labels["provenance"] = "manifest" if manifest.exists() else "filenames"
    if not manifest.exists() and not args.labels_from_names:
        raise SystemExit(
            f"{manifest} is absent: the labels are gx10-1's record and the "
            f"filenames are its inference from them. Re-run with "
            f"--labels-from-names to proceed on the names, which the summary "
            f"will then declare, or copy the manifest in.")
    if labels["disagreements"]:
        raise SystemExit(f"the manifest and the filenames disagree on "
                         f"{labels['disagreements']}; nothing was sent")
    if manifest.exists() and labels["missing_from_manifest"]:
        raise SystemExit(f"{len(labels['missing_from_manifest'])} frame(s) are not in "
                         f"the manifest; nothing was sent")
    key = read_key()

    if args.dry_run:
        chosen = []
        for want in ("person", "empty"):
            match = next((p for p in frames if label_of(p.name) == want), None)
            if match is not None:
                chosen.append(match)
        frames = chosen

    print(f"bench 132+133: {len(frames)} frame(s) from {root}", flush=True)
    print(f"  LABEL PROVENANCE: {labels['provenance']}")
    print(f"  labels from {manifest.name}: {labels['named_person']} with a person, "
          f"{labels['named_empty']} empty, {labels['in_manifest']} of "
          f"{len(frames)} named in it, 0 disagreements", flush=True)
    print(f"  arm G: the gist body (priority {GIST_PRIORITY}, enable_thinking "
          f"False, 640 px q85; live ceiling {GIST_MAX_TOKENS})", flush=True)
    print(f"  arm C: the camera tool's body (priority 0, enable_thinking False, "
          f"{DEFAULT_CAMERA_MAX_PX} px q{DEFAULT_CAMERA_JPEG_QUALITY}; live "
          f"ceiling {DEFAULT_CAMERA_MAX_TOKENS})", flush=True)
    print(f"  bench max_tokens: G {BENCH_MAX_TOKENS_GIST} (above its live 81, so "
          f"the answer's wanted length is visible), C {BENCH_MAX_TOKENS_CAMERA} "
          f"(AT the tool's live ceiling, so a cut of the count line is real)",
          flush=True)
    print("  the key was read by a non-executing parser and is not printed",
          flush=True)

    before = metrics(key)
    rows: list[dict] = []
    for i, path in enumerate(frames):
        raw_bytes = path.read_bytes()
        # EACH ARM'S OWN PRODUCTION ENCODE, not one shared JPEG: the gist sends
        # `downscale_jpeg` (640 px q85 from a BGR array) and the camera tool
        # sends its own `downscale` (Pillow, 640 px, quality from config,
        # optimize=True). They differ in bytes, and the point of "production's
        # body" is that they are allowed to.
        import numpy as np
        from PIL import Image
        with Image.open(io.BytesIO(raw_bytes)) as image:
            rgb = np.asarray(image.convert("RGB"))
        gist_jpeg = downscale_jpeg(rgb[:, :, ::-1].copy())
        cam_jpeg, wh = camera_downscale(raw_bytes, max_px=DEFAULT_CAMERA_MAX_PX,
                                        quality=DEFAULT_CAMERA_JPEG_QUALITY)
        gist_b64 = base64.b64encode(gist_jpeg).decode()
        cam_b64 = base64.b64encode(cam_jpeg).decode()
        for arm, body, jpeg in (("G", gist_body(gist_b64), gist_jpeg),
                                ("C", camera_body(cam_b64), cam_jpeg)):
            counts_before = metrics(key)
            #: Docker wants a stamp it can parse; its own clock is this box's.
            call_started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            row = one_call(body, key)
            counts_after = metrics(key)
            raw = row.pop("_raw", "")
            if arm == "G":
                sentence, activity, interruptible, activity_raw = parse_structured(raw)
                row.update({"sentence_chars": len(sentence), "activity": activity,
                            "activity_raw": activity_raw,
                            "interruptible": interruptible,
                            "lines_found": (activity != "unknown"
                                            or activity_raw is not None
                                            or interruptible is not None)})
            else:
                found = _COUNT_LINE.search(raw)
                row.update({"people_in_frame": (int(found.group(1)) if found else None),
                            "count_parsed": found is not None})
            row.update({
                "arm": arm, "frame": path.name, "label": label_of(path.name),
                "frame_index": i, "jpeg_bytes": len(jpeg),
                "source_bytes": len(raw_bytes),
                "source_wh": (list(wh[:2]) if arm == "C" else None),
                "count_deltas": {k: round(counts_after.get(k, 0.0)
                                          - counts_before.get(k, 0.0), 3)
                                 for k in sorted(set(counts_before) | set(counts_after))},
            })
            row["clean"] = bool(row["count_deltas"]) and all(
                abs(v - 1.0) < 1e-6 for v in row["count_deltas"].values())
            # A SUSPICIOUS ROW ASKS THE ENGINE BEFORE THIS RUN BLAMES THE MODEL:
            # an empty answer, a parse that found nothing, or tokens spent with
            # no content are all shapes a DEGRADED call takes, and on gx10-1 that
            # failure exits 0 with a complete-looking result (its 2026-10-02
            # finding). Asked only when needed, so 80 healthy calls cost nothing.
            suspicious = (row.get("error") or not row.get("raw_chars")
                          or (arm == "G" and not row.get("lines_found"))
                          or (arm == "C" and not row.get("count_parsed")))
            if suspicious:
                row["engine_log"] = engine_log_since(call_started)
            rows.append(row)
            if arm == "G":
                print(f"  {path.name[:28]:28s} G {row['label']:6s} "
                      f"tok={row.get('completion_tokens')} "
                      f"act={row.get('activity')} int={row.get('interruptible')} "
                      f"clean={row['clean']}", flush=True)
            else:
                print(f"  {'':28s} C {row['label']:6s} "
                      f"tok={row.get('completion_tokens')} "
                      f"count={row.get('people_in_frame')} "
                      f"clean={row['clean']}", flush=True)
    after = metrics(key)

    g = [r for r in rows if r["arm"] == "G"]
    c = [r for r in rows if r["arm"] == "C"]

    def by_label(sub: list[dict], label: str) -> list[dict]:
        return [r for r in sub if r["label"] == label]

    summary: dict = {
        "frames": len(frames), "labels": labels,
        "metrics_before": before, "metrics_after": after,
        "requests_in_window": round(
            max((after.get(k, 0.0) - before.get(k, 0.0)) for k in after) if after else 0.0, 1),
        "bench_max_tokens": {"G": BENCH_MAX_TOKENS_GIST,
                             "C": BENCH_MAX_TOKENS_CAMERA},
        "live_ceilings": {"gist": GIST_MAX_TOKENS, "camera": DEFAULT_CAMERA_MAX_TOKENS},
    }

    # ---- brief 132's two questions, BY LABEL ----------------------------
    for label in ("person", "empty"):
        sub = [r for r in by_label(g, label) if r.get("completion_tokens") is not None]
        values = [r["interruptible"] for r in sub if r.get("interruptible") is not None]
        acts: dict[str, int] = {}
        for r in sub:
            acts[r.get("activity") or "none"] = acts.get(r.get("activity") or "none", 0) + 1
        summary[f"gist_{label}"] = {
            "n": len(sub),
            "lines_found": sum(1 for r in sub if r.get("lines_found")),
            "activity_counts": acts,
            "activity_raw": sorted({r["activity_raw"] for r in sub if r.get("activity_raw")}),
            "interruptible_values": sorted(set(values)),
            "interruptible_n": len(values),
            #: THE QUESTION PLANNING RULED ON: is it a scale or a bit?
            "interruptible_strictly_between": sum(1 for v in values if 0.0 < v < 1.0),
            "completion_p50": (statistics.median(
                [r["completion_tokens"] for r in sub]) if sub else None),
            "over_live_ceiling": sum(1 for r in sub
                                     if (r.get("completion_tokens") or 0) > GIST_MAX_TOKENS),
        }
    #: DISCRIMINATION, as a pair of distributions and not a score: the enum is
    #: not a classifier with a ground truth, and the empty half is the control
    #: that makes `idle` readable.
    summary["enum_discriminates"] = {
        "person": summary["gist_person"]["activity_counts"],
        "empty": summary["gist_empty"]["activity_counts"],
        "vocabulary": list(ACTIVITIES),
    }

    # ---- brief 133's pre-build read ------------------------------------
    for label in ("person", "empty"):
        sub = [r for r in by_label(c, label) if r.get("completion_tokens") is not None]
        expect_zero = label == "empty"
        disagreements = [
            {"frame": r["frame"], "label": r["label"], "people_in_frame": r["people_in_frame"]}
            for r in sub
            if r.get("people_in_frame") is not None
            and ((expect_zero and r["people_in_frame"] != 0)
                 or (not expect_zero and r["people_in_frame"] < 1))]
        summary[f"count_{label}"] = {
            "n": len(sub),
            "parsed": sum(1 for r in sub if r.get("count_parsed")),
            #: THE HAZARD THE SMOKE RUN FOUND: the count line is LAST, after a
            #: thorough description, so `finish_reason='length'` and an
            #: unparseable answer are the SAME event. Counted separately, because
            #: "the model would not answer" and "the ceiling ate the answer" want
            #: opposite fixes -- the second says ask the closed question FIRST.
            "finish_length": sum(1 for r in sub
                                 if r.get("finish_reason") == "length"),
            "cut_and_unparsed": sum(1 for r in sub
                                    if r.get("finish_reason") == "length"
                                    and not r.get("count_parsed")),
            "values": sorted({r["people_in_frame"] for r in sub
                              if r.get("people_in_frame") is not None}),
            #: THE LABEL IS NOMINAL (gx10-1's word): a disagreement is LISTED by
            #: frame, never silently scored away, because the roster that made
            #: the label is the thing 133 exists to check.
            "disagreements": disagreements,
            "completion_p50": (statistics.median(
                [r["completion_tokens"] for r in sub]) if sub else None),
            "over_live_ceiling": sum(1 for r in sub if (r.get("completion_tokens") or 0)
                                     > DEFAULT_CAMERA_MAX_TOKENS),
        }

    summary["clean_rows"] = {"G": sum(1 for r in g if r["clean"]),
                             "C": sum(1 for r in c if r["clean"]),
                             "G_total": len(g), "C_total": len(c)}
    summary["errors"] = sum(1 for r in rows if r.get("error"))
    #: THE DEGRADED-CALL CHECK's own result, so a reader of the summary can tell
    #: "the model would not answer" from "the engine was in trouble".
    asked = [r for r in rows if r.get("engine_log")]
    summary["engine_checked"] = {
        "rows_asked": len(asked),
        "rows_with_suspicious_engine_lines": sum(
            1 for r in asked if (r["engine_log"].get("suspicious") or 0) > 0),
        "unreadable": sum(1 for r in asked if r["engine_log"].get("container") is None),
    }

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = pathlib.Path(args.out) / f"frames-{stamp}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    print(json.dumps(summary, indent=1), flush=True)
    print(f"wrote {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
