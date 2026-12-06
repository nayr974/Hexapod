"""BRIEF 787 Parts 2-3 and 802 Part B's G0/G1: the arms, run on gx10-2.

  python -I bench/787/arms787.py run ARM          (787 arms, through tools/bakeoff.run_arm)
  python -I bench/787/arms787.py gestures ARM     (802 G0 / G1)

WHERE THINGS ARE. The frozen sample, his labels and the `yardstick.gesture`
rows were read ONCE from gx10-1's store opened `mode=ro` (the harness's own
SAMPLE_SQL / LABELS_SQL) into a mode-600 dump in the scratch dir; the frames
were copied into mode-700 dirs there (planning 2026-12-05: frames may move
between the two boxes for the arms, into mode-700 dirs; removed after). This
file never writes a frame: raw rows are `bakeoff.ROW_FIELDS` (ids and text).

THE READERS (the current path, `perception.gist` / `perception.sev`):
  Tier B (gx10-2 192.168.88.3:8004, model `tier-b`, Qwen3.6-35B-A3B): the gist,
    `GIST_SYSTEM` + `QUESTION`, one JPEG at 640 px q85, `max_tokens` 81,
    thinking off, JUDGING sampling (0.2 / 0.8 / 20).
  Tier A (gx10-1 127.0.0.1:18300 through an ssh -L tunnel, `qwen3.8-flash-next`):
    the scene-event describe, `sev.PROMPT` over an mp4 of the clip at 2 fps,
    960 px, q65 frames, `max_tokens` 256, thinking off, DESCRIBING (0.2).
  Every bench request is sent at priority 10 (the live ambient work is 1, a
  turn 0), straight to the engine: no brain, no session, never 'reachy'.

MAPPINGS, fixed before any arm ran: the gist's `interruptible` 0..1 is
free >= 0.67, occupied <= 0.33, else partly; `people_in_frame` 0/1/2+;
`activity` as the model said it (`unknown` stays `unknown`, scored wrong).
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "tools"), str(REPO / "perception/src")]

import bakeoff  # noqa: E402
import benchguard  # noqa: E402
from perception import gist as G  # noqa: E402
from perception import sev as V  # noqa: E402

SCR = pathlib.Path(os.environ["BENCH787_SCRATCH"])
ROWS = SCR / "data/store_rows.json"
FRAMES = SCR / "frames"
GFRAMES = SCR / "gframes/g-20261205T222055Z"
RAW = REPO / "bench/787/raw"
GRAW = REPO / "bench/802/raw"
FACTS = RAW / "facts.jsonl"
WINDOWS = RAW / "windows.jsonl"

TIER_B = os.environ.get("BENCH_TIER_B", "http://192.168.88.3:8004")
TIER_A = os.environ.get("BENCH_TIER_A", "http://127.0.0.1:18300")
TIER_A_MODEL = "qwen3.8-flash-next"
BENCH_PRIORITY = 10
S2 = "g-20261205T222055Z"
WAIT_BOUND_S = 1800.0


def _key() -> str:
    """Tier B's key by a non-executing parse of ONE name, never printed: on
    gx10-2 `VLLM_API_KEY` (speech-box.env), on gx10-1 `BRAIN_TIER_B_KEY`
    (perception.env, the gist's own)."""
    for f, name in (("~/.config/hexapod/perception.env", "BRAIN_TIER_B_KEY"),
                    ("~/.config/hexapod/speech-box.env", "VLLM_API_KEY")):
        try:
            lines = open(os.path.expanduser(f)).read().splitlines()
        except OSError:
            continue
        for line in lines:
            k, _, v = line.strip().partition("=")
            if k == name:
                return v.strip().strip("'\"")
    return ""


# ------------------------------------------------------------ images

def _cv():
    import cv2
    import numpy as np
    return cv2, np


def _read(path) -> "object":
    cv2, _ = _cv()
    return cv2.imread(str(path))


def jpeg(bgr, max_px: int = 640, q: int = 85) -> bytes:
    cv2, _ = _cv()
    h, w = bgr.shape[:2]
    s = min(1.0, max_px / float(max(h, w)))
    if s < 1.0:
        bgr = cv2.resize(bgr, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, q])
    return buf.tobytes()


def crops(bgr, boxes, pad: float = 0.2, cap: int = 768):
    """Native-resolution crops round each person box (padded 20%, long edge capped)."""
    h, w = bgr.shape[:2]
    out = []
    for b in boxes:
        if b["label"] != "person":
            continue
        x1, y1, x2, y2 = b["xyxy"]
        px, py = (x2 - x1) * pad, (y2 - y1) * pad
        c = bgr[max(0, int(y1 - py)):min(h, int(y2 + py)), max(0, int(x1 - px)):min(w, int(x2 + px))]
        if c.size:
            out.append(c)
    return out


def composite(bgr, extra, wide_px: int = 640, cap: int = 768):
    """One image (Tier B takes one): the wide frame at 640 on top, the crops at
    native resolution (long edge capped at 768) side by side below it."""
    cv2, np = _cv()
    h, w = bgr.shape[:2]
    s = wide_px / float(max(h, w))
    wide = cv2.resize(bgr, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    tiles = []
    for c in extra:
        ch, cw = c.shape[:2]
        k = min(1.0, cap / float(max(ch, cw)))
        tiles.append(cv2.resize(c, (round(cw * k), round(ch * k)), interpolation=cv2.INTER_AREA)
                     if k < 1.0 else c)
    if not tiles:
        return wide
    row_h = max(t.shape[0] for t in tiles)
    row_w = sum(t.shape[1] for t in tiles)
    W = max(wide.shape[1], row_w)
    canvas = np.zeros((wide.shape[0] + row_h, W, 3), dtype=np.uint8)
    canvas[:wide.shape[0], :wide.shape[1]] = wide
    x = 0
    for t in tiles:
        canvas[wide.shape[0]:wide.shape[0] + t.shape[0], x:x + t.shape[1]] = t
        x += t.shape[1]
    return canvas


def mp4(paths, max_edge: int = 960) -> bytes:
    """`sev.build_clip`'s mux: frames already at 2 Hz, 960 px, mp4v."""
    frames = [(float(i), pathlib.Path(p).read_bytes()) for i, p in enumerate(paths)]
    clip = V.build_clip(frames, max_edge=max_edge, scratch_dir=str(SCR / "mux"))
    if not clip.mp4:
        raise RuntimeError(f"mux failed ({len(frames)} frames)")
    return clip.mp4


def data_url(b: bytes, mime: str = "image/jpeg") -> str:
    return f"data:{mime};base64," + base64.b64encode(b).decode("ascii")


# ------------------------------------------------------------ calls

def chat(guard, base: str, body: dict, key: str = "", timeout: float = 180.0) -> dict:
    body = {**body, "priority": BENCH_PRIORITY}
    req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    with guard.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    ch = data["choices"][0]
    u = data.get("usage") or {}
    return {"text": (ch["message"].get("content") or "").strip(),
            "reasoning": ch["message"].get("reasoning_content") or ch["message"].get("reasoning"),
            "finish": ch.get("finish_reason"),
            "tokens": {"in": u.get("prompt_tokens"), "out": u.get("completion_tokens")}}


def gist_body(model: str, img: bytes, *, system: str = G.GIST_SYSTEM, question: str = G.QUESTION,
              max_tokens: int = G.GIST_MAX_TOKENS, thinking: dict | None = None) -> dict:
    b = {"model": model, "max_tokens": max_tokens, "temperature": 0.2, "top_p": 0.8, "top_k": 20,
         "messages": [{"role": "system", "content": system},
                      {"role": "user", "content": [{"type": "text", "text": question},
                                                   {"type": "image_url",
                                                    "image_url": {"url": data_url(img)}}]}]}
    b.update(thinking if thinking is not None else
             {"chat_template_kwargs": {"enable_thinking": False}})
    return b


def inter_bin(x) -> str | None:
    if x is None:
        return None
    return "free" if x >= 0.67 else "occupied" if x <= 0.33 else "partly"


def closed_from_gist(text: str) -> dict:
    a = G.parse_answer(text)
    return {"people": a.people_in_frame, "doing": a.activity_raw or a.activity,
            "interruptible": inter_bin(a.interruptible), "sentence": a.text}


def sev_body(content: list, prompt: str = V.PROMPT, max_tokens: int = V.MAX_TOKENS) -> dict:
    return {"model": TIER_A_MODEL, "max_tokens": max_tokens, "temperature": 0.2,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": content + [{"type": "text", "text": prompt}]}]}


def _add(t1, t2):
    if not t1:
        return t2
    if not t2:
        return t1
    return {k: (t1.get(k) or 0) + (t2.get(k) or 0) for k in ("in", "out")}


def facts() -> dict:
    return {json.loads(line)["clip"]: json.loads(line) for line in FACTS.read_text().splitlines()}


GROUNDED = ("Facts from the robot's detectors for this frame (trust them for who and how "
            "many; they can miss someone who is partly hidden):\n{facts}\n\n")


def facts_text(f: dict) -> str:
    people = [b for b in f["boxes"] if b["label"] == "person"]
    objs = sorted({b["label"] for b in f["boxes"] if b["label"] != "person"})
    lines = [f"- people boxed: {len(people)}" + "".join(
        f"\n  - person at x {b['xyxy'][0]}-{b['xyxy'][2]}, y {b['xyxy'][1]}-{b['xyxy'][3]} "
        f"of {f['w']}x{f['h']} (score {b['score']})" for b in people)]
    lines.append("- named faces in the room: " + (", ".join(f["names"]) if f["names"] else "none"))
    lines.append("- objects in view: " + (", ".join(objs) if objs else "none"))
    return "\n".join(lines)


WHAT_CHANGED = (
    "Two frames from the robot's camera: the FIRST and the LAST of a short scene, in that "
    "order. Reply with EXACTLY four lines, nothing else:\n"
    "CHANGED: <what changed between the two frames, in one short sentence; NONE if nothing "
    "did. Only what is visible; never invent a detail.>\n"
    "people_in_frame: <integer, in the last frame>\n"
    "activity: one of idle, desk, eating, talking, moving, resting, unknown\n"
    "interruptible: a number from 0 to 1, how free the person looks to be interrupted right "
    "now (1 is free, 0 is deeply occupied)")


class Arm:
    live = True

    def __init__(self, name):
        self.name = name
        self.key = _key()
        self.f = facts()


class A0(Arm):
    """The current path: a gist on Tier B for every item's closed answers (a
    clip's middle frame), plus Tier A's describe on a clip's mp4."""
    base_b = TIER_B
    model_b = "tier-b"
    thinking = None
    max_tokens = G.GIST_MAX_TOKENS

    def closed_img(self, item, bgr):
        return jpeg(bgr)

    def system(self, item):
        return G.GIST_SYSTEM

    def answer(self, item, frames, guard):
        k = len(item["paths"]) // 2
        bgr = _read(item["paths"][k])
        r = chat(guard, self.base_b, gist_body(self.model_b, self.closed_img(item, bgr),
                                                system=self.system(item),
                                                max_tokens=self.max_tokens,
                                                thinking=self.thinking),
                 key=self.key if self.base_b == TIER_B else "")
        out = closed_from_gist(r["text"])
        out["tokens"] = r["tokens"]
        if item["kind"] == "clip" and self.describes:
            d = self.describe(item, bgr, guard)
            out["description"] = d["text"]
            out["tokens"] = _add(out["tokens"], d["tokens"])
        return out

    describes = True

    def describe(self, item, bgr, guard):
        content = [{"type": "video_url", "video_url": {"url": data_url(mp4(item["paths"]), "video/mp4")}}]
        return chat(guard, TIER_A, sev_body(content))


class A1(A0):
    """Sharper input: the wide frame plus a native-resolution crop round each
    person boxed in that frame (one composite image for Tier B, which takes one;
    the crops as extra image parts beside the mp4 for Tier A)."""

    def closed_img(self, item, bgr):
        return jpeg(composite(bgr, crops(bgr, self.f[item["clip"]]["boxes"])),
                    max_px=10_000)

    def system(self, item):
        return G.GIST_SYSTEM + ("\nThe image shows the camera's wide view on top and, below "
                                "it, a close-up of each person the robot's detector found.")

    def describe(self, item, bgr, guard):
        cs = crops(bgr, self.f[item["clip"]]["boxes"])
        content = [{"type": "video_url", "video_url": {"url": data_url(mp4(item["paths"]), "video/mp4")}}]
        content += [{"type": "image_url", "image_url": {"url": data_url(jpeg(c, max_px=768))}}
                    for c in cs]
        prompt = V.PROMPT + ("\nAfter the clip: a close-up of each person the robot's detector "
                             "found in its middle frame." if cs else "")
        return chat(guard, TIER_A, sev_body(content, prompt=prompt))


class A2(A0):
    """The grounded prompt: the detectors' facts stated first."""

    def system(self, item):
        return GROUNDED.format(facts=facts_text(self.f[item["clip"]])) + G.GIST_SYSTEM

    def describe(self, item, bgr, guard):
        content = [{"type": "video_url", "video_url": {"url": data_url(mp4(item["paths"]), "video/mp4")}}]
        prompt = GROUNDED.format(facts=facts_text(self.f[item["clip"]])) + V.PROMPT
        return chat(guard, TIER_A, sev_body(content, prompt=prompt))


class A3(Arm):
    """Scene items only: a what-changed prompt over the first and last frame,
    on Tier A (the clip reader), its four lines parsed for all answers."""

    def answer(self, item, frames, guard):
        if item["kind"] != "clip":
            raise RuntimeError("not a scene item (A3 is for scene items only)")
        a, b = _read(item["paths"][0]), _read(item["paths"][-1])
        content = [{"type": "image_url", "image_url": {"url": data_url(jpeg(a, 960, 65))}},
                   {"type": "image_url", "image_url": {"url": data_url(jpeg(b, 960, 65))}}]
        r = chat(guard, TIER_A, sev_body(content, prompt=WHAT_CHANGED))
        m = re.search(r"CHANGED\s*[:\-]\s*(.+)", r["text"], re.I)
        out = closed_from_gist(r["text"])
        out["description"] = m.group(1).strip() if m else r["text"]
        out["tokens"] = r["tokens"]
        return out


class A4(A0):
    """Qwen4-35B-A3B (MTP 1) on the gist's read, in the Tier B window, on the
    bench engine at 127.0.0.1:18404 (no key, loopback). Closed questions only."""
    base_b = "http://127.0.0.1:18404"
    describes = False


class A4off(A4):
    thinking = {"chat_template_kwargs": {"enable_thinking": False}}


class A4low(A4):
    # decision 351: "one run of it with light thinking on". The ceiling is
    # raised so the thinking does not eat the three lines (81 would).
    thinking = {"reasoning_effort": "low"}
    max_tokens = 2048


class Small(A0):
    """Part 3: a small VLM on gx10-2 beside the live units, the gist's read,
    closed questions only (bench engine at 127.0.0.1:18420, model `small`)."""
    base_b = "http://127.0.0.1:18420"
    model_b = "small"
    describes = False


ARMS = {"A0": A0, "A1": A1, "A2": A2, "A3": A3, "A4off": A4off, "A4low": A4low,
        "P3a": Small, "P3b": Small}


# ------------------------------------------------------------ the guard

class Starter:
    """benchguard.start with planning's bound: after 30 min of refusals the
    arm runs anyway under the guard and is marked `beside_turns`."""

    def __init__(self, arm: str):
        self.arm, self.t0, self.beside = arm, time.time(), False

    def __call__(self):
        while True:
            try:
                src = bakeoff.LocalSource() if os.environ.get("BENCH_WATCH") == "local" else None
                g = benchguard.start(source=src,
                                     quiet_s=0 if self.beside else benchguard.QUIET_S)
            except benchguard.Stopped:
                raise
            except SystemExit as e:
                if not str(e.code).startswith("REFUSED") or "could not be read" in str(e.code):
                    raise
                if time.time() - self.t0 >= WAIT_BOUND_S:
                    self.beside = True
                    continue
                print(f"{self.arm}: {e.code}", flush=True)
                time.sleep(60)
                continue
            self.log({"event": "guard_start", "last_turn": g.last_turn,
                      "age_s": round(g.age_s or 0), "beside_turns": self.beside})
            return g

    def log(self, rec):
        rec = {"arm": self.arm, "at": benchguard.utc(time.time()), **rec}
        with open(WINDOWS, "a") as fh:
            fh.write(json.dumps(rec) + "\n")


# ------------------------------------------------------------ items

def items() -> list[dict]:
    s = json.loads(ROWS.read_text())["sample"]
    out = []
    for cid in s["clip_ids"]:
        held = s["clips"][cid]
        out.append({"clip": cid, "kind": held["kind"], "day": held["day"], "files": held["files"],
                    "paths": [str(FRAMES / held["day"] / pathlib.PurePath(f).name)
                              for f in held["files"]],
                    "strata": held.get("strata") or {}, "candidate": held.get("candidate") or {},
                    "scored": True})
    return out


def run(arm_name: str, only: str | None = None) -> None:
    arm = ARMS[arm_name](arm_name)
    its = items()
    if only:
        its = [i for i in its if i["kind"] == only]
    st = Starter(arm_name)
    st.log({"event": "arm_start"})
    path = bakeoff.run_arm(arm, its, RAW, guard_start=st, resume_max_s=6 * 3600)
    st.log({"event": "arm_end", "rows": len(path.read_text().splitlines())})


# ------------------------------------------------------------ gestures (802)

GESTURE_LIST = ("stop (open palm), shh (finger to lips), one_moment (one raised finger), "
                "phone_to_ear, cupped_ear (hand cupped to ear), thumbs_up, thumbs_down, nod, "
                "head_shake, shrug, wave, beckon, point_object (pointing at an object), "
                "point_robot (pointing at the camera), point_self (pointing at himself), "
                "peace (peace sign)")
GESTURE_Q = ("These frames are from the robot's camera, in time order. Which ONE of these "
             f"gestures is the person making: {GESTURE_LIST}; or none if he is making none of "
             "them. Reply with exactly one word from the list, or none.")
GESTURE_WORDS = ("stop", "shh", "one_moment", "phone_to_ear", "cupped_ear", "thumbs_up",
                 "thumbs_down", "nod", "head_shake", "shrug", "wave", "beckon", "point_object",
                 "point_robot", "point_self", "peace", "none")


def gesture_word(text: str) -> str:
    t = text.strip().lower().replace("-", "_").replace(" ", "_").strip(".`'\"")
    for w in sorted(GESTURE_WORDS, key=len, reverse=True):
        if w in t:
            return w
    return f"unparsed:{text[:40]}"


def holds() -> list[dict]:
    g = [r for r in json.loads(ROWS.read_text())["gestures"] if r["session"] == S2]
    fr = [json.loads(line) for line in (GFRAMES / "frames.jsonl").read_text().splitlines() if line]
    for h in g:
        span = [f for f in fr if h["t_start"] <= f["captured_at"] <= h["t_end"]]
        # 2 Hz, as the clip path keeps (sev.SAMPLE_HZ)
        kept, last = [], None
        for f in span:
            if last is None or f["captured_at"] - last >= 0.5:
                kept.append(f)
                last = f["captured_at"]
        h["span_n"], h["paths"] = len(span), [str(GFRAMES / f["file"]) for f in kept]
    return g


def gestures(arm_name: str) -> None:
    out = GRAW / f"{arm_name}.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(line)["row"] for line in out.read_text().splitlines() if line}
    st = Starter(arm_name)
    st.log({"event": "arm_start"})
    key = _key()
    guard = st()
    try:
        for h in holds():
            if h["id"] in done:
                continue
            while True:
                t0 = time.monotonic()
                try:
                    if arm_name == "G0":
                        content = [{"type": "video_url", "video_url": {
                            "url": data_url(mp4(h["paths"]), "video/mp4")}}]
                        r = chat(guard, TIER_A, sev_body(content, prompt=GESTURE_Q, max_tokens=16))
                    else:
                        idx = [round(i * (len(h["paths"]) - 1) / 5) for i in range(6)]
                        parts = [{"type": "image_url", "image_url": {
                            "url": data_url(jpeg(_read(h["paths"][i]), 960, 65))}} for i in idx]
                        body = {"model": "tier-b", "max_tokens": 16, "temperature": 0.2,
                                "top_p": 0.8, "top_k": 20,
                                "chat_template_kwargs": {"enable_thinking": False},
                                "messages": [{"role": "user", "content": parts + [
                                    {"type": "text", "text": GESTURE_Q}]}]}
                        r = chat(guard, "http://127.0.0.1:18404", body)
                    wall = time.monotonic() - t0
                    guard.check()
                    row = {"row": h["id"], "prompt": h["prompt"], "truth": h["gesture"],
                           "distance": h["distance"], "frames_sent": len(h["paths"]),
                           "span_frames": h["span_n"], "answer": gesture_word(r["text"]),
                           "text": r["text"][:200], "wall_s": round(wall, 3),
                           "tokens": r["tokens"], "error": None}
                except benchguard.Stopped as e:
                    print(f"{arm_name}: {e.code}", flush=True)
                    guard.close()
                    guard = st()
                    continue
                except Exception as e:  # noqa: BLE001
                    row = {"row": h["id"], "prompt": h["prompt"], "truth": h["gesture"],
                           "distance": h["distance"], "answer": None,
                           "error": f"{type(e).__name__}: {e}"[:300],
                           "wall_s": round(time.monotonic() - t0, 3)}
                break
            with open(out, "a") as fh:
                fh.write(json.dumps(row, sort_keys=True) + "\n")
    finally:
        guard.close()
    st.log({"event": "arm_end"})


if __name__ == "__main__":
    (SCR / "mux").mkdir(mode=0o700, exist_ok=True)
    if sys.argv[1] == "run":
        run(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        gestures(sys.argv[2])
