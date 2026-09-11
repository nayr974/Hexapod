"""Task 28 Part C.2: one image request through the API, with a small PNG.

The brief asks whether the image loads and answers and at what wall time, and
if it refuses, the exact error and whether a vision variant of the recipe
exists (recorded, not tried).

The PNG is generated here rather than fetched: a 64x64 image, left half red and
right half blue, with a 16x16 green square in the centre. That is a question
with a checkable answer, so a plausible-sounding reply that ignores the pixels
can be told from one that read them.
"""
from __future__ import annotations
import base64, json, struct, sys, time, urllib.request, zlib, pathlib

URL = "http://127.0.0.1:18300/v1/chat/completions"
MODEL = "qwen3.8-flash-next"
HERE = pathlib.Path(__file__).resolve().parent


def png(width: int = 64, height: int = 64) -> bytes:
    rows = []
    for y in range(height):
        row = bytearray([0])  # filter byte 0 for every scanline
        for x in range(width):
            if 24 <= x < 40 and 24 <= y < 40:
                row += bytes((0, 200, 0))
            elif x < width // 2:
                row += bytes((220, 0, 0))
            else:
                row += bytes((0, 0, 220))
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def ask(data_uri: str, question: str, timeout: float = 120.0) -> dict:
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": data_uri}},
        ]}],
        "max_tokens": 128,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            wall = time.monotonic() - t0
            return {"ok": True, "status": r.status, "wall_s": wall,
                    "body": json.loads(r.read().decode())}
    except urllib.error.HTTPError as e:
        wall = time.monotonic() - t0
        return {"ok": False, "status": e.code, "wall_s": wall,
                "error": e.read().decode(errors="replace")}
    except Exception as e:  # noqa: BLE001 - the exact failure is the result
        return {"ok": False, "status": None, "wall_s": time.monotonic() - t0,
                "error": f"{type(e).__name__}: {e}"}


def main() -> int:
    blob = png()
    (HERE / "probe.png").write_bytes(blob)
    uri = "data:image/png;base64," + base64.b64encode(blob).decode()
    print(f"  PNG: {len(blob)} bytes, 64x64, data URI {len(uri)} chars")
    q = ("What colours are in this image, and where is each one? "
         "Answer in one sentence.")
    out = ask(uri, q)
    out["question"] = q
    out["png_bytes"] = len(blob)
    out["expected"] = "red left half, blue right half, green square in the centre"
    if out["ok"]:
        msg = out["body"]["choices"][0]["message"]
        print(f"  ANSWERED in {out['wall_s']:.2f} s: {msg.get('content')!r}")
        out["answer"] = msg.get("content")
        out["usage"] = out["body"].get("usage")
    else:
        print(f"  REFUSED/FAILED status={out['status']} after {out['wall_s']:.2f} s")
        print(f"  exact error: {out['error'][:600]}")
    (HERE / "image-probe.json").write_text(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
