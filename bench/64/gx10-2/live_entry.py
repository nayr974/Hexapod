"""GX1 child entry for Task64; verifies every reviewed source before live mode."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

ROOT = Path("/home/ryan/Repos/Hexapod")
FILES = {
    "bench/64/gx10-2/package.py": (
        "616c139f5f74354b78c60bb99125127effd1ab762865b796e2d0da077df34bf3"
    ),
    "bench/63/gx10-2/adapter.py": (
        "041d90651a0565921ea5198d114b7022633b1dc079231ab34e4e637927d3a6cc"
    ),
    "bench/61/gx10-1/c_run.py": (
        "b3d7f9c67b79fd64812dc804c87fac84154079f75ccdaf98718a51bbdd0f8622"
    ),
    "bench/61/gx10-1/c_checks.py": (
        "1d2054527cc056954834cc8892a77e957474c54b9d37905808bd756994def025"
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
    import sys

    from package import main as package_main

    sys.argv = ["package.py", "live", "--out", str(args.out)]
    package_main()


if __name__ == "__main__":
    main()
