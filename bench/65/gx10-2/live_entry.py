"""GX1 child entry for Task65; verify reviewed sources before live mode."""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

ROOT = (
    Path(__file__).resolve().parents[3]
    if os.environ.get("TASK65_OFFLINE_LIVE") == "1"
    else Path("/home/ryan/Repos/Hexapod")
)
FILES = {
    "bench/65/gx10-2/package.py": (
        "9c97084de9e8fa4b4094679988cd1a8daaad4fcac93c642c01171239a0729477"
    ),
    "bench/65/gx10-2/cancellation_controls.py": (
        "5452e6bf72dba94f940260b8840ab53916aaa2d69174c0dd69a0d0ca14d278db"
    ),
    "bench/63/gx10-2/adapter.py": (
        "041d90651a0565921ea5198d114b7022633b1dc079231ab34e4e637927d3a6cc"
    ),
    "bench/61/gx10-1/c_run.py": (
        "b3d7f9c67b79fd64812dc804c87fac84154079f75ccdaf98718a51bbdd0f8622"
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
