"""GX1 child entry for Task65; verify reviewed sources before live mode."""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path("/home/ryan/Repos/Hexapod")
FILES = {
    "bench/65/gx10-2/package.py": (
        "7e74bcfcdb4ebc800e518cc98e0674708c4e9679746913d1b62c8c59eb80c04a"
    ),
    "bench/65/gx10-2/cancellation_controls.py": (
        "778b0fe075f76477ae0c29e137143ab414dd1de893c9dc762133209530250bc4"
    ),
    "bench/63/gx10-2/adapter.py": (
        "041d90651a0565921ea5198d114b7022633b1dc079231ab34e4e637927d3a6cc"
    ),
    "brain/src/brain/turn/pacing.py": (
        "a8160a5911fd86105f3058701498979e3aa33049b0f9f7dc4e91abcb0aa08f86"
    ),
    "brain/src/brain/turn/engine.py": (
        "2413c254e06547b71b8cd98b8e1f6a68b36ef4b10cd2d6d6e72ab60a7447e700"
    ),
    "brain/src/brain/gateway_voice/tts.py": (
        "73950dd64818de6ae9675df175a0c3a8872aeef388275390cd9914ffeb03e43d"
    ),
    "bench/60/gx10-1/fixture.json": (
        "079aa4141b556cf01badb8b5f19e38b28463488b16106ea2f5e8b8ca4a2eb9eb"
    ),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    for relative, expected in FILES.items():
        actual = sha(ROOT / relative)
        if actual != expected:
            raise RuntimeError(f"source hash mismatch {relative}: {actual} != {expected}")
    from package import main as package_main

    sys.argv = ["package.py", "live", "--out", str(args.out)]
    package_main()


if __name__ == "__main__":
    main()
