"""BRIEF 861: the interruptible read's instruction, before and after, on his 120.

Run ON gx10-1 (the frames, the store and Tier A are there), from a scratch copy:

    ~/bench861/tools/{bakeoff,benchguard}.py   (this worktree's, unchanged)
    ~/bench861/bench/861/arm861.py             (this file)
    ~/bench861/after_gist.py                   (this worktree's perception/src/perception/gist.py)
    ~/bench861/facts.jsonl                     (bench/787/raw/facts.jsonl: 787's person boxes)

    cd ~/bench861 && /home/ryan/Repos/Hexapod/.venv/bin/python -I bench/861/arm861.py ARM

THE HARNESS is `tools/bakeoff.py`: its sample and labels reads (store `mode=ro`),
its hard-linked frames under `~/bench-archive/perception/yardstick/`, and its
`run_arm` (one row per item, ids and text only). The first round (B0, B1, B1c,
B2, T0, T1) ran under `benchguard`; planning's 861 (b) ruling: no quiet wait and
no stop at his speech for an arm with no timing column (a score on labels), so
the (b) round runs unguarded (`live = False`). The arms are 787's A0 and A1
gist read with only the system prompt varied; `ARM` is a name and the
after file's prompt is the one the arm runs, except:

  B0 / T0   Tier B / Tier A, the live tree's `GIST_SYSTEM` (before)
  ...c      787's A1 composite (wide on top, a native crop round each person box
            below) and A1's one added sentence; a reference, never landed
  B... / T...   Tier B (192.168.88.3:8004) / Tier A (perception.env's address)

Round one: B1/T1/B1c the desk wording, B2 a second wording (both cost
`activity: desk`). Round (b): BW/TW/BWc the occupied signs only in the
interruptible line; BV/TV/BVc the signs on their own line after the three.
Round S: `GIST_SYSTEM` as on main (seed 861) plus one signs call on the same
frame (`SIGNS_SYSTEM`), interruptible set by `interruptible_from`; B0s is the
same seeded gist alone, for the byte-equal `doing` check. S is guarded (it has
a timing column), without a quiet wait.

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
import time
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
    live = False   # 861 (b): unguarded, see the docstring

    def __init__(self, name: str, *, url: str, key: str, model: str, system: str,
                 crops: bool = False, seed: int | None = None) -> None:
        self.name, self.url, self.key, self.model = name, url, key, model
        self.system, self.crops, self.seed = system, crops, seed
        self.facts = ({json.loads(x)["clip"]: json.loads(x)
                       for x in FACTS.read_text("utf-8").splitlines() if x}
                      if crops else {})

    def picture(self, item, frames) -> bytes:
        from PIL import Image
        img = Image.open(io.BytesIO(frames[len(frames) // 2])).convert("RGB")
        if self.crops:
            return jpeg(composite(img, self.facts[item["clip"]]["boxes"]), max_px=10_000)
        return jpeg(img)

    def post(self, guard, system: str, pic: bytes, max_tokens: int):
        """One completion: `(text, usage, wall_s)`."""
        body = {"model": self.model, "max_tokens": max_tokens, "priority": PRIORITY,
                "temperature": 0.2, "top_p": 0.8, "top_k": 20,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": [
                                 {"type": "text", "text": G.QUESTION},
                                 {"type": "image_url", "image_url": {
                                     "url": "data:image/jpeg;base64,"
                                            + base64.b64encode(pic).decode("ascii")}}]}]}
        if self.seed is not None:
            body["seed"] = self.seed
        req = urllib.request.Request(
            self.url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.key}"} if self.key else {})})
        t0 = time.monotonic()
        with (guard.urlopen(req, timeout=120) if guard is not None
              else urllib.request.urlopen(req, timeout=120)) as r:
            data = json.loads(r.read())
        wall = time.monotonic() - t0
        return ((data["choices"][0]["message"].get("content") or "").strip(),
                data.get("usage") or {}, wall)

    def answer(self, item, frames, guard):
        text, u, _ = self.post(guard, self.system, self.picture(item, frames),
                               G.GIST_MAX_TOKENS)
        a = G.parse_answer(text)
        return {"people": a.people_in_frame, "doing": a.activity_raw or a.activity,
                "interruptible": inter_bin(a.interruptible), "description": None,
                "tokens": {"in": u.get("prompt_tokens"), "out": u.get("completion_tokens")}}


#: Arm S (planning's 861 ruling): the gist exactly as on main, and beside it
#: ONE small call on the same frame for his three occupied signs, yes or no.
SIGNS_SYSTEM = (
    "You are the robot's eyes. Look at the person in the frame and answer on "
    "three lines and nothing else, each yes or no:\n"
    "controller: <yes or no: a game controller is in a hand>\n"
    "headphones: <yes or no: headphones are on the head>\n"
    "microphone: <yes or no: the person is talking into a microphone>"
)
SIGNS = ("controller", "headphones", "microphone")
SIGNS_MAX_TOKENS = 24
SEED = 861


def parse_signs(text: str) -> dict[str, bool | None]:
    out: dict[str, bool | None] = dict.fromkeys(SIGNS)
    for line in text.lower().splitlines():
        k, _, v = line.strip().strip("-* ").partition(":")
        k = k.strip()
        if k in out:
            v = v.strip().strip(".<> ")
            out[k] = True if v.startswith("yes") else False if v.startswith("no") else None
    return out


def interruptible_from(gist_word: str | None, signs: dict[str, bool | None]) -> str | None:
    """The rule: any sign is occupied; no sign lowers the gist's occupied to
    free; partly and free stay as the gist said."""
    if any(signs.get(k) for k in SIGNS):
        return "occupied"
    if gist_word == "occupied":
        return "free"
    return gist_word


class SignsArm(GistArm):
    """`S`: the gist (main's prompt, seeded) and the signs call; the row's
    interruptible by `interruptible_from`. Every item's signs, the gist's own
    word and the signs call's time and tokens go to `signs861.jsonl` (ids and
    text only). Guarded: this arm has a timing column (the signs call), so his
    onset stops the item and it is re-read."""
    live = True

    def answer(self, item, frames, guard):
        pic = self.picture(item, frames)
        text, u, _ = self.post(guard, self.system, pic, G.GIST_MAX_TOKENS)
        a = G.parse_answer(text)
        gword = inter_bin(a.interruptible)
        stext, su, swall = self.post(guard, SIGNS_SYSTEM, pic, SIGNS_MAX_TOKENS)
        signs = parse_signs(stext)
        guard.check()
        with open(RAW / "signs861.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"clip": item["clip"], "gist": gword, "signs": signs,
                                 "text": stext[:200], "wall_s": round(swall, 4),
                                 "tokens": {"in": su.get("prompt_tokens"),
                                            "out": su.get("completion_tokens")},
                                 "at": bakeoff.utc()}, sort_keys=True) + "\n")
        return {"people": a.people_in_frame, "doing": a.activity_raw or a.activity,
                "interruptible": interruptible_from(gword, signs), "description": None,
                "tokens": {"in": u.get("prompt_tokens"), "out": u.get("completion_tokens")}}


def make(name: str) -> GistArm:
    if name in ("S", "B0s"):
        kw = {"url": TIER_B, "key": env_one("BRAIN_TIER_B_KEY"), "model": "tier-b",
              "system": G.GIST_SYSTEM, "seed": SEED}
        return SignsArm(name, **kw) if name == "S" else GistArm(name, **kw)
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
        last, age = conn.execute(
            "select max(ts), round((julianday('now') - julianday(max(ts))) * 86400) "
            "from turns where source in ('voice','web') and session_id='reachy'").fetchone()
    finally:
        conn.close()
    print(f"arm861: {name} start {bakeoff.utc()} items {len(items)}; his last voice "
          f"turn {last}, {age:.0f} s before (gx10-1's clock)", flush=True)
    # S has a timing column: guarded (stopped at his onset, the item re-read),
    # with no quiet wait (planning's 861 ruling).
    path = bakeoff.run_arm(arm, items, RAW, guard_start=lambda: bakeoff.benchguard.start(
        source=bakeoff.LocalSource(), quiet_s=0))
    rows = path.read_text("utf-8").splitlines()
    print(f"arm861: {name} end {bakeoff.utc()} rows {len(rows)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
