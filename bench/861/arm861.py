"""BRIEF 861: the interruptible read's instruction, before and after, on his 120.

Run ON gx10-1 (the frames, the store and Tier A are there), from a scratch copy:

    ~/bench861/tools/{bakeoff,benchguard}.py   (this worktree's, unchanged)
    ~/bench861/bench/861/arm861.py             (this file)
    ~/bench861/after_gist.py                   (this worktree's perception/src/perception/gist.py)
    ~/bench861/facts.jsonl                     (bench/787/raw/facts.jsonl: 787's person boxes)

    cd ~/bench861 && /home/ryan/Repos/Hexapod/.venv/bin/python -I bench/861/arm861.py ARM

THE HARNESS is `tools/bakeoff.py`: its sample and labels reads (store `mode=ro`),
its hard-linked frames under `~/bench-archive/perception/yardstick/`, its
`run_arm` (one row per item, ids and text only, resumed after a stop) and its
guard (`benchguard.start` with the local watch, stopped at his onset). B0, B1,
B1c and T0 started under the 600 s quiet check; planning then dropped the quiet
wait for 861 (a score on labels, no timing column), so the arms after start
with `quiet_s=0` and keep the onset stop. The arms are 787's A0 and A1 gist read
with only the system prompt varied:

  B0   Tier B, the live tree's `GIST_SYSTEM` (before), the middle frame at 640 px q85
  B1   Tier B, the worktree's `GIST_SYSTEM` (after), same frame
  B1c  Tier B, after + 787's A1 composite (wide on top, a native crop round each
       person box below) and A1's one added sentence; NOT LANDED, a reference
  T0   Tier A, before (the gist's tier when the room is idle, `gist.tier_for`)
  T1   Tier A, after
  B2, T2, B2c   the second wording (the first cost `activity: desk`, 42 -> 24 of 50)

Body as `gist.TierBClient.complete` sends it: `GIST_MAX_TOKENS`, thinking off,
JUDGING sampling (0.2 / 0.8 / 20), priority 10 (bench), straight to the engine:
no brain, no session. Mapping fixed before any arm ran (787's): interruptible
free >= 0.67, occupied <= 0.33, else partly. The JPEG is made with Pillow
(`gist._downscale_jpeg_pillow`'s fit and re-encode; the live venv has no cv2),
so B0 is re-run here rather than 787's A0 being reused.
"""
from __future__ import annotations

import ast
import base64
import io
import json
import pathlib
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parents[2]
LIVE = pathlib.Path("/home/ryan/Repos/Hexapod")
sys.path[:0] = [str(HERE / "tools"), str(LIVE / "perception/src")]

import bakeoff  # noqa: E402

from perception import gist as G  # noqa: E402  (the live tree: before, and parse_answer)

RAW = HERE / "raw"
FACTS = HERE / "facts.jsonl"
TIER_B = "http://192.168.88.3:8004"
PRIORITY = 10
ENV = pathlib.Path("~/.config/hexapod/perception.env").expanduser()
A1_NOTE = ("\nThe image shows the camera's wide view on top and, below "
           "it, a close-up of each person the robot's detector found.")


def env_one(name: str) -> str:
    """ONE name from perception.env by a non-executing parse; never printed."""
    for line in ENV.read_text("utf-8").splitlines():
        k, _, v = line.strip().partition("=")
        if k == name:
            return v.strip().strip("'\"")
    return ""


def after_system() -> str:
    """The worktree's `GIST_SYSTEM`, read as a literal (never executed)."""
    tree = ast.parse((HERE / "after_gist.py").read_text("utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", None) == "GIST_SYSTEM" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("after_gist.py has no GIST_SYSTEM")


def jpeg(img, max_px: int = G.MAX_PX, q: int = G.JPEG_QUALITY) -> bytes:
    from PIL import Image
    longest = max(img.width, img.height)
    if longest > max_px:
        s = max_px / float(longest)
        img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))),
                         Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=q, optimize=True)
    return buf.getvalue()


def composite(img, boxes, pad: float = 0.2, cap: int = 768):
    """787's A1 composite: the wide frame at 640 on top, a native crop (20 %
    pad, long edge <= 768) round each person box side by side below."""
    from PIL import Image
    s = 640 / float(max(img.width, img.height))
    wide = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    tiles = []
    for b in boxes:
        if b["label"] != "person":
            continue
        x1, y1, x2, y2 = b["xyxy"]
        px, py = (x2 - x1) * pad, (y2 - y1) * pad
        c = img.crop((max(0, int(x1 - px)), max(0, int(y1 - py)),
                      min(img.width, int(x2 + px)), min(img.height, int(y2 + py))))
        k = min(1.0, cap / float(max(c.width, c.height)))
        tiles.append(c.resize((round(c.width * k), round(c.height * k)), Image.LANCZOS)
                     if k < 1.0 else c)
    if not tiles:
        return wide
    canvas = Image.new("RGB", (max(wide.width, sum(t.width for t in tiles)),
                               wide.height + max(t.height for t in tiles)))
    canvas.paste(wide, (0, 0))
    x = 0
    for t in tiles:
        canvas.paste(t, (x, wide.height))
        x += t.width
    return canvas


def inter_bin(x):
    if x is None:
        return None
    return "free" if x >= 0.67 else "occupied" if x <= 0.33 else "partly"


class GistArm:
    live = True

    def __init__(self, name: str, *, url: str, key: str, model: str, system: str,
                 crops: bool = False) -> None:
        self.name, self.url, self.key, self.model = name, url, key, model
        self.system, self.crops = system, crops
        self.facts = ({json.loads(x)["clip"]: json.loads(x)
                       for x in FACTS.read_text("utf-8").splitlines() if x}
                      if crops else {})

    def answer(self, item, frames, guard):
        from PIL import Image
        img = Image.open(io.BytesIO(frames[len(frames) // 2])).convert("RGB")
        if self.crops:
            pic = jpeg(composite(img, self.facts[item["clip"]]["boxes"]), max_px=10_000)
        else:
            pic = jpeg(img)
        body = {"model": self.model, "max_tokens": G.GIST_MAX_TOKENS, "priority": PRIORITY,
                "temperature": 0.2, "top_p": 0.8, "top_k": 20,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": self.system},
                             {"role": "user", "content": [
                                 {"type": "text", "text": G.QUESTION},
                                 {"type": "image_url", "image_url": {
                                     "url": "data:image/jpeg;base64,"
                                            + base64.b64encode(pic).decode("ascii")}}]}]}
        req = urllib.request.Request(
            self.url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.key}"} if self.key else {})})
        with guard.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
        text = (data["choices"][0]["message"].get("content") or "").strip()
        u = data.get("usage") or {}
        a = G.parse_answer(text)
        return {"people": a.people_in_frame, "doing": a.activity_raw or a.activity,
                "interruptible": inter_bin(a.interruptible), "description": None,
                "tokens": {"in": u.get("prompt_tokens"), "out": u.get("completion_tokens")}}


def make(name: str) -> GistArm:
    before, after = G.GIST_SYSTEM, after_system()
    if before == after:
        raise SystemExit("REFUSED: the after prompt equals the live tree's")
    if name.startswith("B"):
        kw = {"url": TIER_B, "key": env_one("BRAIN_TIER_B_KEY"), "model": "tier-b"}
    else:
        kw = {"url": env_one("PERCEPTION_GIST_A_URL") or env_one("PERCEPTION_SEV_URL"),
              "key": env_one("PERCEPTION_GIST_A_KEY") or env_one("PERCEPTION_SEV_KEY"),
              "model": (env_one("PERCEPTION_GIST_A_MODEL") or env_one("PERCEPTION_SEV_MODEL")
                        or "tier-a")}
        if not kw["url"]:
            raise SystemExit("REFUSED: no Tier A address in perception.env")
    # B0 / T0 the live tree's prompt; any other arm the after file's as it
    # stood when that arm ran (B1/T1 the first wording, B2/T2 the second),
    # with A1's sentence and composite when the name ends in `c`.
    crops = name.endswith("c")
    system = before if name in ("B0", "T0") else after + (A1_NOTE if crops else "")
    return GistArm(name, system=system, crops=crops, **kw)


def main() -> int:
    name = sys.argv[1]
    arm = make(name)
    conn = bakeoff.open_store()
    try:
        items = bakeoff.load_items(
            conn, linked=pathlib.Path(bakeoff.YARDSTICK_DEFAULT_DIR).expanduser())
    finally:
        conn.close()
    print(f"arm861: {name} start {bakeoff.utc()} items {len(items)}", flush=True)
    # Planning 2026-12-07 (861): no quiet wait for a score on labels (no
    # timing column here); the guard's onset stop and resume stand.
    def guard_start():
        return bakeoff.benchguard.start(source=bakeoff.LocalSource(), quiet_s=0)

    path = bakeoff.run_arm(arm, items, RAW, guard_start=guard_start, resume_max_s=1800.0)
    rows = path.read_text("utf-8").splitlines()
    print(f"arm861: {name} end {bakeoff.utc()} rows {len(rows)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
