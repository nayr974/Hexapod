"""`python -m brain`, the same entry point as the `brain` console script."""

from __future__ import annotations

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
